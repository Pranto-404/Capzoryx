"""LoRA training of the second Hisab-LM on one 16 GB card, without Unsloth, so it also runs on Windows.

    python ml/hisab_lm/train_local.py --data D:/hisab-train/data --out D:/hisab-train/v2 --base unsloth/gemma-3-4b-it --revision <sha>

Reads the files made by build_corpus_v2.py, trains on the answers only, keeps the checkpoint with the best validation loss and writes
the merged model, which `ollama create -q q4_K_M` turns into a local model.
"""
import argparse
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForImageTextToText, AutoProcessor, Trainer, TrainingArguments

SEED, LIMIT = 20261213, 1792


class AnswerTrainer(Trainer):
    """Word scores are worked out for the answer only. Scoring the whole prompt needs 27 GB, because Gemma has 262,000 tokens."""

    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
        labels = inputs.pop('labels')
        whole = self.accelerator.unwrap_model(model).get_base_model()
        hidden = whole.model(**inputs).last_hidden_state[:, :-1]
        wanted = labels[:, 1:] != -100
        loss = torch.nn.functional.cross_entropy(whole.lm_head(hidden[wanted]).float(), labels[:, 1:][wanted], reduction='sum')
        loss = loss / (num_items_in_batch if num_items_in_batch is not None else wanted.sum())
        return (loss, {}) if return_outputs else loss


def read(folder):
    """The two splits, if they still match the manifest and hold only synthetic rows."""
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
    out = {}
    for name in ('train', 'validation'):
        raw = (folder / f'{name}.jsonl').read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest[name]['sha256']:
            raise SystemExit(f'{name}.jsonl does not match manifest.json')
        out[name] = [json.loads(line) for line in raw.decode().splitlines()]
        if any(r['source'] != 'synthetic' for r in out[name]):
            raise SystemExit('only synthetic rows may be used')
    return out, manifest


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--base', required=True)
    p.add_argument('--revision', required=True)
    p.add_argument('--epochs', type=float, default=2)
    p.add_argument('--rate', type=float, default=1e-4)
    p.add_argument('--steps', type=int, default=-1, help='stop early; for a quick check')
    p.add_argument('--resume', action='store_true')
    p.add_argument('--adapter', type=Path, help='the adapter folder of an earlier run to continue from')
    a = p.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', a.revision):
        p.error('use the full commit SHA of the base model')
    rows, manifest = read(a.data)
    processor = AutoProcessor.from_pretrained(a.base, revision=a.revision)
    tokenizer = processor.tokenizer
    model = AutoModelForImageTextToText.from_pretrained(a.base, revision=a.revision, dtype=torch.bfloat16, attn_implementation='sdpa', device_map={'': 0}, use_kernels=False)
    model.config.use_cache = False
    model.enable_input_require_grads()
    if a.adapter:  # go on from an earlier run instead of from the plain base model
        model = PeftModel.from_pretrained(model, a.adapter, is_trainable=True)
    else:  # the language layers only: the picture part of Gemma is not trained
        model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, bias='none',
                                                 target_modules=r'.*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)'))
    model.print_trainable_parameters()
    end = tokenizer.convert_tokens_to_ids('<end_of_turn>')

    def tokens(row):
        system, user, answer = (m['content'] for m in row['messages'])
        # the same text Ollama's Gemma template builds: the system text is a user turn of its own
        prompt = tokenizer(f'<bos><start_of_turn>user\n{system}<end_of_turn>\n<start_of_turn>user\n{user}<end_of_turn>\n<start_of_turn>model\n',
                           add_special_tokens=False)['input_ids']
        reply = tokenizer(answer, add_special_tokens=False)['input_ids'] + [end]
        return dict(input_ids=prompt + reply, labels=[-100] * len(prompt) + reply)

    sets = {name: [t for t in map(tokens, part) if len(t['input_ids']) <= LIMIT] for name, part in rows.items()}
    print({k: (len(v), sum(len(t['input_ids']) for t in v) // len(v)) for k, v in sets.items()}, flush=True)

    def collate(batch):
        size = max(len(r['input_ids']) for r in batch)

        def pad(key, value):
            return torch.tensor([r[key] + [value] * (size - len(r[key])) for r in batch])
        ids = pad('input_ids', tokenizer.pad_token_id)
        return dict(input_ids=ids, labels=pad('labels', -100), token_type_ids=torch.zeros_like(ids),
                    attention_mask=torch.tensor([[1] * len(r['input_ids']) + [0] * (size - len(r['input_ids'])) for r in batch]))

    every = max(1, len(sets['train']) // 16 // (4 if a.adapter else 2))
    started = time.time()
    trainer = AnswerTrainer(model=model, train_dataset=sets['train'], eval_dataset=sets['validation'], data_collator=collate, args=TrainingArguments(
        output_dir=str(a.out / 'checkpoints'), num_train_epochs=a.epochs, max_steps=a.steps, per_device_train_batch_size=1, gradient_accumulation_steps=16,
        per_device_eval_batch_size=1, learning_rate=a.rate, lr_scheduler_type='cosine', warmup_steps=20, bf16=True, seed=SEED, report_to='none', logging_steps=10,
        gradient_checkpointing=True, gradient_checkpointing_kwargs={'use_reentrant': False}, eval_strategy='steps', save_strategy='steps', eval_steps=every,
        save_steps=every, save_total_limit=2, load_best_model_at_end=True, metric_for_best_model='eval_loss', greater_is_better=False,
        prediction_loss_only=True, remove_unused_columns=False, dataloader_num_workers=0))
    trainer.train(resume_from_checkpoint=a.resume or None)
    print('peak GPU memory GB', round(torch.cuda.max_memory_reserved() / 1e9, 1), flush=True)
    evidence = dict(base=a.base, base_revision=a.revision, data=manifest, epochs=a.epochs, learning_rate=a.rate, continued_from=a.adapter and a.adapter.parent.name, lora_rank=16, seed=SEED,
                    best_validation_loss=trainer.state.best_metric, steps=trainer.state.global_step, minutes=round((time.time() - started) / 60),
                    gpu=torch.cuda.get_device_name(0))
    model.save_pretrained(a.out / 'adapter')
    merged = model.merge_and_unload()
    merged.config.use_cache = True
    merged.save_pretrained(a.out / 'merged', safe_serialization=True)
    processor.save_pretrained(a.out / 'merged')
    for name in ('tokenizer.model', 'added_tokens.json'):  # Ollama needs both; without them its replies are garbled
        shutil.copy(hf_hub_download(a.base, name, revision=a.revision), a.out / 'merged' / name)
    (a.out / 'training.json').write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf8')
    print(json.dumps(evidence, indent=1))


if __name__ == '__main__':
    main()
