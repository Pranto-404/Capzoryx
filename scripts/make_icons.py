"""Draw the Capzoryx mark into every file that cannot use web/src/Logo.tsx: favicon, app icons, Android icon, opening screen.

Run from the repository root: python scripts/make_icons.py  (needs Chrome and Pillow for the PNG files)
"""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PUBLIC = Path('web/public')
STOPS = '<stop stop-color="#0fbf73"/><stop offset=".55" stop-color="#39ff8f"/><stop offset="1" stop-color="#c9ff4a"/>'


def defs(name):
    return f'<defs><linearGradient id="{name}" x1="8" y1="40" x2="38" y2="8" gradientUnits="userSpaceOnUse">{STOPS}</linearGradient></defs>'


def full(name='g'):
    return (defs(name) + f'<path class="mark-ring" pathLength="1" d="M23.47 8.81A15.2 15.2 0 1 0 39.19 24.53" fill="none" stroke="url(#{name})" stroke-width="5.6" stroke-linecap="round"/>'
            '<rect class="mark-bar" x="16.4" y="26.6" width="4" height="5.4" rx="1.6" fill="#f2fff8"/><rect class="mark-bar late" x="22.2" y="23" width="4" height="9" rx="1.6" fill="#f2fff8"/>'
            '<g class="mark-pointer"><g transform="translate(32.6 15.4) rotate(45) scale(1.12)"><path d="M0-10 7.4 8 0 4.2Z" fill="#7bd61f"/><path d="M0-10-7.4 8 0 4.2Z" fill="#c9ff4a"/></g></g>')


def small(name='g'):
    return (defs(name) + f'<path d="M22.52 9.88A14.2 14.2 0 1 0 38.12 25.48" fill="none" stroke="url(#{name})" stroke-width="7"/>'
            '<g transform="translate(31.6 16.4) rotate(45) scale(1.3)"><path d="M0-10 7.4 8 0 4.2Z" fill="#7bd61f"/><path d="M0-10-7.4 8 0 4.2Z" fill="#c9ff4a"/></g>')


def chrome():
    for path in (shutil.which('google-chrome'), shutil.which('chromium'), 'C:/Program Files/Google/Chrome/Application/chrome.exe'):
        if path and os.path.exists(path):
            return path
    raise SystemExit('Chrome is needed to draw the PNG files')


def shot(html, out, width, height):
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder, 'page.html')
        page.write_text(html, encoding='utf-8')
        subprocess.run([chrome(), '--headless=new', '--disable-gpu', '--hide-scrollbars', '--default-background-color=00000000',
                        '--allow-file-access-from-files', f'--user-data-dir={folder}/p', f'--window-size={width},{height}',
                        '--virtual-time-budget=2000', f'--screenshot={Path(out).resolve()}', page.as_uri()], check=True, capture_output=True)
    from PIL import Image
    Image.open(out).save(out, optimize=True)


def icon(size, rounded, scale):
    inset = 24 - 24 * scale
    tile = f'<rect width="48" height="48" rx="{13 if rounded else 0}" fill="url(#t)"/>'
    sky = '<defs><radialGradient id="t" cx=".5" cy="1" r="1"><stop stop-color="#0c3f2a"/><stop offset="1" stop-color="#04140b"/></radialGradient></defs>'
    return (f'<body style="margin:0;background:transparent"><svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 48 48" style="display:block">'
            f'{sky}{tile}<g transform="translate({inset} {inset}) scale({scale})">{full()}</g></svg></body>')


def preview():
    font = (Path('web/src/fonts') / 'anek-latin.woff2').resolve().as_uri()
    chips = ''.join(f'<span>{x}</span>' for x in ('Speak or snap a record', 'Cash warnings', 'True loan cost', 'Never moves money'))
    return f'''<style>@font-face{{font-family:A;src:url({font});font-weight:100 900}}*{{box-sizing:border-box}}
body{{margin:0;width:1280px;height:640px;overflow:hidden;background:#04110a;color:#effaf4;font-family:A,sans-serif;position:relative}}
.sky{{position:absolute;inset:0;background:radial-gradient(circle at 86% 1250px,#04110a 899px,rgba(226,255,238,.9) 900px,rgba(57,255,143,.34) 903px,rgba(31,224,138,.16) 960px,transparent 1250px)}}
main{{position:relative;padding:74px 92px}}.b{{display:flex;align-items:center;gap:24px;font-size:46px;font-weight:700}}.b b,h1 b{{color:#39ff8f}}
h1{{font-size:66px;line-height:1.06;margin:66px 0 66px;font-weight:750;letter-spacing:-.015em}}h1 b{{display:block}}
.c{{display:flex;gap:14px}}.c span{{border:1px solid rgba(200,255,224,.28);background:rgba(4,17,10,.55);border-radius:40px;padding:15px 22px;font-size:24px;font-weight:550;color:#cfe9db}}
.big{{position:absolute;right:74px;top:104px}}</style><div class="sky"></div>
<svg class="big" width="300" height="300" viewBox="4 4 40 40">{full('h')}</svg>
<main><div class="b"><svg width="92" height="92" viewBox="0 0 48 48"><rect width="48" height="48" rx="13" fill="#0a2a1b"/>{full('i')}</svg><span>Capzoryx <b>Copilot</b></span></div>
<h1>See your cash weeks ahead.<b>Decide before it runs short.</b></h1><div class="c">{chips}</div></main>'''


def android():
    # 108dp canvas, the safe circle is 66dp: the 48-unit mark is drawn at 1.36x and centred.
    k = 1.36
    move = 54 - 24 * k
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Made by scripts/make_icons.py -->
<vector xmlns:android="http://schemas.android.com/apk/res/android" xmlns:aapt="http://schemas.android.com/aapt"
    android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
    <path android:fillColor="#04140B" android:pathData="M0,0h108v108h-108z"/>
    <group android:translateX="{move:.2f}" android:translateY="{move:.2f}" android:scaleX="{k}" android:scaleY="{k}">
        <path android:pathData="M23.47,8.81A15.2,15.2 0,1 0,39.19 24.53" android:strokeWidth="5.6" android:strokeLineCap="round">
            <aapt:attr name="android:strokeColor">
                <gradient android:type="linear" android:startX="8" android:startY="40" android:endX="38" android:endY="8">
                    <item android:offset="0" android:color="#0FBF73"/>
                    <item android:offset="0.55" android:color="#39FF8F"/>
                    <item android:offset="1" android:color="#C9FF4A"/>
                </gradient>
            </aapt:attr>
        </path>
        <path android:pathData="M18,26.6h0.8a1.6,1.6 0,0 1,1.6 1.6v2.2a1.6,1.6 0,0 1,-1.6 1.6h-0.8a1.6,1.6 0,0 1,-1.6 -1.6v-2.2a1.6,1.6 0,0 1,1.6 -1.6z" android:fillColor="#F2FFF8"/>
        <path android:pathData="M23.8,23h0.8a1.6,1.6 0,0 1,1.6 1.6v5.8a1.6,1.6 0,0 1,-1.6 1.6h-0.8a1.6,1.6 0,0 1,-1.6 -1.6v-5.8a1.6,1.6 0,0 1,1.6 -1.6z" android:fillColor="#F2FFF8"/>
        <group android:translateX="32.6" android:translateY="15.4" android:rotation="45" android:scaleX="1.12" android:scaleY="1.12">
            <path android:pathData="M0,-10L7.4,8L0,4.2Z" android:fillColor="#7BD61F"/>
            <path android:pathData="M0,-10L-7.4,8L0,4.2Z" android:fillColor="#C9FF4A"/>
        </group>
    </group>
</vector>
'''


if __name__ == '__main__':
    (PUBLIC / 'favicon.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="48" height="48" rx="13" fill="#04140b"/>' + small() + '</svg>\n', encoding='utf-8', newline='\n')
    shot(icon(192, True, 1), PUBLIC / 'icon-192.png', 192, 192)
    shot(icon(512, True, 1), PUBLIC / 'icon-512.png', 512, 512)
    shot(icon(512, False, .8), PUBLIC / 'icon-maskable.png', 512, 512)
    shot(preview(), PUBLIC / 'og-image.png', 1280, 640)
    Path('web/android/app/src/main/res/mipmap-anydpi/capzoryx_mark.xml').write_text(android(), encoding='utf-8', newline='\n')
    page = Path('web/index.html')
    html = page.read_text(encoding='utf-8')
    html = re.sub(r'<svg class="boot-mark".*?</svg>', lambda _: f'<svg class="boot-mark" viewBox="0 0 48 48">{full("boot-g")}</svg>', html, flags=re.S)
    page.write_text(html, encoding='utf-8', newline='\n')
