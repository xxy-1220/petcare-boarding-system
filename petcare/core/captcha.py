"""后端动态生成图片验证码：Pillow 画图，返回内存中的 PNG 字节流（不落盘）。"""

import io
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# 候选字符刻意去掉 I、O、0、1 这些容易看错的字符，降低"明明输对却报错"的概率
CHARS = "ABCDEFGHJKLMNPQRSTUVWXY3456789"

# 字体按顺序探测，第一个存在的就用；都找不到则退回 Pillow 内置字体（换机器不至于崩）
FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
)


def generate_code(length: int = 4) -> str:
    """随机生成验证码字符串（默认 4 位）。"""
    return "".join(random.choice(CHARS) for _ in range(length))


def _load_font(size: int) -> ImageFont.ImageFont:
    """按候选列表找系统字体，找不到就用默认字体兜底。"""
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def render_image(code: str, width: int = 120, height: int = 44) -> io.BytesIO:
    """把验证码画成 PNG，返回 BytesIO（调用方直接塞进 HttpResponse）。

    三层干扰：底色、干扰线、噪点，最后字符逐个随机偏移，防止被简单 OCR 识别。
    """
    image = Image.new("RGB", (width, height), (245, 247, 250))  # 浅灰底色
    draw = ImageDraw.Draw(image)
    font = _load_font(26)

    # 6 条随机斜线：起点终点都随机，颜色取 150-200 的浅灰，压住字符但不遮死
    for _ in range(6):
        x1 = random.randint(0, width)
        y1 = random.randint(0, height)
        x2 = random.randint(0, width)
        y2 = random.randint(0, height)
        draw.line((x1, y1, x2, y2), fill=(random.randint(150, 200),) * 3)

    # 80 个噪点：模拟扫描噪声
    for _ in range(80):
        draw.point(
            (random.randint(0, width), random.randint(0, height)),
            fill=(random.randint(120, 200),) * 3,
        )

    # 逐字符绘制：按等分步长摆放，每个字再随机抖动 ±2 像素、随机深浅颜色
    step = width // (len(code) + 1)
    for index, char in enumerate(code):
        x = step * (index + 1) - 8 + random.randint(-2, 2)
        y = random.randint(4, max(4, height - 32))
        color = (random.randint(20, 110), random.randint(20, 110), random.randint(20, 110))
        draw.text((x, y), char, font=font, fill=color)

    # 轻微柔化，让线条和字融合一些
    image = image.filter(ImageFilter.SMOOTH)

    # 存到内存，不写磁盘：验证码是"用完即弃"的临时图片
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
