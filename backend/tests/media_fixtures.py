"""Generate synthetic OCR/visual documents solely for browser QA."""
from io import BytesIO
from pathlib import Path
import sys

import pymupdf
from PIL import Image, ImageDraw, ImageFont

folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
font=next(p for p in [Path('C:/Windows/Fonts/arial.ttf'),Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')] if p.exists())
image=Image.new('RGB',(1600,440),'white')
draw=ImageDraw.Draw(image)
draw.text((55,70),'Kiểm tra trùng lặp tài liệu nội bộ',font=ImageFont.truetype(str(font),48),fill='black')
draw.text((55,180),'Phân nhóm và quản lý tài liệu',font=ImageFont.truetype(str(font),48),fill='black')
image.save(folder/'words.png')
with pymupdf.open() as doc:
    page=doc.new_page(width=800,height=220)
    page.insert_image(page.rect,filename=str(folder/'words.png'))
    doc.save(folder/'scan.pdf')
picture=Image.new('RGB',(800,600),'white');draw=ImageDraw.Draw(picture)
draw.rectangle((80,80,410,420),fill='#2372a0')
draw.ellipse((330,260,700,550),fill='#cb7528')
draw.line((0,580,780,20),fill='#172833',width=18)
picture.save(folder/'picture.png')
picture.resize((400,300)).save(folder/'resized.jpg',quality=75)
with pymupdf.open() as doc:
    for index in range(7):
        page=doc.new_page()
        page.insert_text((45,65),'unrelated chapter introduction sample' if index<6 else 'this reference passage belongs to the seventh page of our source book')
    doc.save(folder/'book.pdf')
