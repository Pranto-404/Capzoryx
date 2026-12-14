# Walking through the app as a shopkeeper

Date: 14 December 2026. Who: a browser script run for the project team, in the role of the owner of a small grocery shop. **No real shopkeeper took part.**
A trial with real shops is still to come, and this page does not replace it.

How: a local copy of the app, a phone-sized screen (375 x 812), Bangla interface, smart help (cloud AI) off. The script made a new account,
typed 15 sentences the way people say them in a shop, saved a sale, and opened the Today, Customers and More screens.

## What we typed

| Result | Sentences |
|---|---|
| Read correctly (8) | sales of the day in Bangla and in Banglish, rice supplier paid, rent paid yesterday, staff advance, bKash money received, electricity bill, tea and rickshaw in one line |
| Not turned into a draft, and no hint where to go (4) | "I have 20,000 in hand", goods taken on credit, "Rahim owes me 1,500", a supplier payment due on the 20th |
| Read the wrong way (3) | a customer who "diya gelo" 2,000 and still owes 1,500, money brought from home to the shop, goods sent back |

## What we changed

- "দিয়া গেল / diya gelo" now counts as money received. The rest the customer owes is no longer written as the owner's bill.
- Money brought from home to the shop now counts as money in.
- "রহিমকে ৫০০ টাকা ফেরত দিলাম" (I paid Rahim back) was read as money in. It is now money out.
- Goods sent back are marked for the owner to check, because no cash moves by itself.
- When a sentence is about money a customer will pay later, a button now opens the Customers page.
- An empty cash book no longer says "Safe for the next 30 days". It asks for the first record.

Tests for these sentences are in `api/tests/test_voice_batch.py`.

## Still open

- Bangla counts sometimes mix digits, for example "1টি".
- The business setup card comes back on every visit until it is filled in.
- Voice recording needs smart help to be switched on in Settings, and the screen has no button that leads there.
- "I have 20,000 in hand" is understood but cannot be saved as an opening balance from that screen.
- The example on the Bangla welcome screen is still in English.
