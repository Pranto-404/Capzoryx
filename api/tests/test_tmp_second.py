from api.tests.test_owner_questions import shop  # noqa
from api.tests.test_chat_llm import providers  # noqa
from api.tests.test_accounts import world  # noqa
Q = """who are my employees
amar kormochari koto jon
কর্মচারীদের বেতন কত?
how much salary do I pay per month
hello
hi bhai kemon acho
thank you
what can you do
tumi ki ki paro
amar dokane ajke koto bikri holo
গত সপ্তাহে কত বিক্রি হয়েছে?
what did I sell in november
which customer is the most risky
Karim ki time e taka dey?
should I give Karim more credit
karim ke aro baki dibo?
who should I call first today
which bill should I pay first
kon bill ta age dibo
can I delay Padma payment
Padma ke koto dite hobe
when is the Padma bill due
কবে পদ্মার বিল দিতে হবে?
what happens if Karim pays 10 days late
karim 2 lakh dile ki hobe
how do I add a customer
kivabe bill add korbo
how to export my data
amar data ki safe
delete my account
can my accountant see this
ekta hisab rakhar lok add korbo kivabe
what is a safety reserve
safety reserve koto hoya uchit
should I take a loan of 5 lakh at 12% for 12 months
5 lakh taka loan 9% flat 24 mash
can I afford a machine for 80000
80 hajar takar machine kinte parbo?
is my business healthy
amar byabsha ki bhalo cholche
why did my cash go down last month
gato mashe khoroch beshi keno
what is my biggest expense
sobcheye boro khoroch konta
how much VAT do I owe
trade license renew korte koto lage
what is working capital
give me a report for the bank
bank er jonno report
lender er sathe share korbo kivabe
received 5000 from Karim
Karim 5000 taka dilo
paid 1200 for tea
চা বাবদ ৫০০ টাকা খরচ
7000
asdfgh
tell me a joke
cash 30 din por
how accurate is your forecast
can I trust this forecast
ei hisab kotota thik
how many days can I survive without sales
bikri bondho hole koto din cholbe
compare this month with last month
এই মাস আর গত মাস তুলনা করো""".split('\n')


def test_show(shop):  # noqa: F811
    with open('D:/China Comp/hisab-train/second.txt', 'w', encoding='utf8') as f:
        for q in Q:
            r = shop(q)
            f.write(f"Q {q}\n  A [{r.get('intent') or r.get('kind') or ''}] {(r.get('text') or str(r))[:420]}\n")
