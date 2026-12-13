"""Questions about coming days and incoming money, asked of a made-up shop whose sums were worked out by hand."""
import uuid
from datetime import timedelta

from api.app.accounts import today_bd
from api.app.chat.brain import day_label
from api.tests.test_accounts import signup, world  # noqa: F401


def load(c):
    def add(**f):
        days=f.pop('days',0);rev = c.get('/api/workspace').json()['dataset_revision']
        if 'due' in f:f['due_on']=str(today_bd()+timedelta(days=f.pop('due')))
        r=c.post('/api/workspace/records',json=dict(request_id=str(uuid.uuid4()),effective_on=str(today_bd()+timedelta(days=days)),expected_revision=rev,**f));assert r.status_code==201,r.text
    add(kind='cash',amount_minor=15000000,memo='Opening sales')
    add(kind='cash',amount_minor=2000000,direction='outflow',memo='Shop rent')
    add(kind='cash',amount_minor=350000,direction='outflow',memo='Electricity bill')
    add(kind='invoice',amount_minor=2000000,vendor_id='rahman-logistics',invoice_number='RL-1',due=3,trust_vendor=True)
    add(kind='invoice',amount_minor=3500000,vendor_id='dhaka-packaging',invoice_number='DP-1',due=6,trust_vendor=True)
    add(kind='cash',amount_minor=14000000,direction='outflow',status='scheduled',memo='Raw materials',days=6)
    for name,amount,due in (('Karim Store',850000,2),('Salma Boutique',420000,12)):
        customer=c.post('/api/workspace/customers',json=dict(request_id=str(uuid.uuid4()),name=name))
        r=c.post('/api/workspace/receivables',json=dict(request_id=str(uuid.uuid4()),customer_id=customer.json()['id'],currency='BDT',amount_minor=amount,issued_on=str(today_bd()),due_on=str(today_bd()+timedelta(days=due))));assert r.status_code==201,r.text


def test_coming_days_and_incoming_money(world):  # noqa: F811
    """Cash 1,26,500 today. Karim owes 8,500 due in 2 days, Salma 4,200 in 12. Bills: 20,000 in 3 days, 35,000 in 6; 1,40,000 planned in 6."""
    c, _ = world
    signup(c, 'days_owner')
    load(c)

    def day(n, lang='bl'):
        return day_label(today_bd() + timedelta(days=n), lang)
    six, month = today_bd() + timedelta(days=6), today_bd() + timedelta(days=12)
    for question, expected in (
        (f'{six.day} tarikhe amar cash koto thakbe?', '-৳60,000'),
        (f'How much money will I have on {month.day} {month:%b}?', '-৳55,800'),
        ('kal amar hate koto thakbe?', '৳1,26,500 thakbe'),
        ('porshu cash koto thakbe?', '৳1,35,000'),
        ('amar hate ekhon koto taka?', 'Ekhon apnar hate ৳1,26,500'),
        ('amar cash keno kome jabe?', day(6)),
        ('Why did my cash go down?', 'money out was ৳23,500'),
        ('kalke ke taka dibe?', f'Er por: Karim Store, ৳8,500, praye {day(2)}'),
        ('কাল কে টাকা দেবে?', 'এরপর: Karim Store'),
        ('ei shoptahe koto taka ashbe?', '৳8,500 ashar kotha'),
        ('agami mashe koto taka ashbe?', '৳12,700'),
        ('Karim er kache koto pabo?', '৳8,500'),
        ('Which customer pays late?', 'Nobody is late'),
        ('kon customer deri kore?', 'Keu deri koreni'),
        ('কে দেরিতে দেয়?', 'কেউ দেরি করেনি'),
        ('ami lav korsi?', '৳1,26,500'),
        ('shob bill dekhao', '৳55,000'),
        ('flat rin e khoroch beshi keno?', 'ফ্ল্যাট'),
    ):
        answer = c.post('/api/chat/message', json={'text': question}).json()
        assert expected in str(answer.get('text')), (question, answer)
