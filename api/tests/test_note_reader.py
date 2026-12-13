"""Short payment notes as people say and type them. These sentences were written by hand, apart from the training corpus."""
import subprocess
import sys
from pathlib import Path

import pytest

from api.app.note_reader import read

ROOT = Path(__file__).resolve().parents[2]
NOTES = [
    ('Rahim bhai 500 taka dilo', 'in', 500),
    ('rahim ke 500 dilam', 'out', 500),
    ('ami karim ke 2 hajar 500 taka dilam', 'out', 2500),
    ('dokan vara 12000 dilam', 'out', 12000),
    ('aj bikri 8500', 'in', 8500),
    ('chal kinlam 3 bosta 2500 kore', 'out', 7500),
    ('5 ta shirt bechlam 450 taka kore', 'in', 2250),
    ('sold 3 shirts 2400 taka', 'in', 2400),
    ('karim er kache 5000 pabo', 'owed', 5000),
    ('karim amar kache 5000 pabe', 'due', 5000),
    ('মায়ের ওষুধ কিনলাম ৮০০ টাকা', 'out', 800),
    ('বিদ্যুৎ বিল ২৩৫০ টাকা দিলাম', 'out', 2350),
    ('রহিম ভাই ২ হাজার টাকা দিয়ে গেছে', 'in', 2000),
    ('আজ দোকানে বিক্রি হইছে ১২ হাজার ৫০০', 'in', 12500),
    ('করিমরে ৫০০ টাকা দিছি', 'out', 500),
    ('সাড়ে তিন হাজার টাকা পাইছি', 'in', 3500),
    ('দেড় লাখ টাকা লোন পাইছি', 'in', 150000),
    ('আড়াই হাজার টাকা বাজার করলাম', None, 0),
    ('500 taka dilam na', None, 0),
    ('rahim 500 dey nai', None, 0),
    ('I paid Rahman 5k for freight', 'out', 5000),
    ('received 20,000 from Karim Traders', 'in', 20000),
    ('Karim paid me 1500 yesterday', 'in', 1500),
    ('paid the electricity bill 3200', 'out', 3200),
    ('how much did I pay 500?', None, 0),
    ('bought 10 kg rice at 70 each', 'out', 700),
    ('got 3 lakh 20 thousand from bank', 'in', 320000),
    ('transport 300 ar cha 50', None, 0),
    ('rahim 500 karim 300 dilo', None, 0),
    ('gave 500 to Salma', 'out', 500),
    ('Salma gave 500', 'in', 500),
    ('kal rahim ke 500 dibo', None, 0),
    ('1200 taka khoroch holo packaging e', 'out', 1200),
    ('staff salary 15000', 'out', 15000),
    ('bKash e 3000 ashche karim theke', 'in', 3000),
    ('ek hajar taka dilam rickshaw vara', 'out', 1000),
    ('2 dozen dim 150 taka dozen', None, 0),
    ('পঁচিশ হাজার টাকা জমা দিলাম ব্যাংকে', None, 0),
    ('customer 700 taka dise', 'in', 700),
    ('mama ke 1 hajar dhar dilam', None, 0),
    ('sat sho taka pailam', 'in', 700),
    ('at hajar taka dilam', 'out', 8000),
    ('paid 250 at the shop', 'out', 250),
    ('ajke 5 jon customer theke 2500 pailam', 'in', 2500),
    ('01712345678 e 500 taka pathalam', 'out', 500),
    ('২০২৬-১২-১০ তারিখে ৯০০ টাকা দিলাম', 'out', 900),
    ('রহিমের কাছ থেকে ৫০০০ টাকার মাল বাকিতে নিলাম', 'due', 5000),
    ('রহিম ৫০০০ টাকার মাল বাকিতে নিলো', 'owed', 5000),
    ('supplier ke 20 hajar advance dilam', None, 0),
    ('half price e 600 taka diye jama kinlam', 'out', 600),
    ('5 lakh 3 hajar taka Rofiq ke dilam', 'out', 503000),
    ('2 lakh 5 hajar pailam', 'in', 205000),
    ('aj 720 taka pailam', 'in', 720),
    ('Karim dilo 500, thuri 600', 'in', 600),
    ('35 taka dore 20 ta dim kine anlam', 'out', 700),
    ('ডিম ২৪ পিস বিক্রি, ৩৫ করে, মোট ৮৪০', 'in', 840),
    ('30 din pore Bashir ke 5.5k dite hobe', 'due', 5500),
]


@pytest.mark.parametrize('text,kind,amount', NOTES)
def test_a_note_is_read_right_or_left_to_the_owner(text, kind, amount):
    found = read(text)
    assert found is None if kind is None else found and found[:2] == (kind, amount)


def test_the_browser_has_the_same_rules():
    subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'scripts' / 'build_note_rules.py'), '--check'], check=True)
