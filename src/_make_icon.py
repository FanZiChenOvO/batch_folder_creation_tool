"""生成 exe 图标：蓝底 + 白色文件夹 + 镂空加号"""
from PIL import Image, ImageDraw

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

# 圆角底板（竖向渐变）
grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
gd = ImageDraw.Draw(grad)
top = (56, 132, 255)
bottom = (24, 62, 178)
for y in range(S):
    t = y / (S - 1)
    c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    gd.line([(0, y), (S, y)], fill=c + (255,))

mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([24, 24, S - 24, S - 24], radius=215, fill=255)
img.paste(grad, (0, 0), mask)

d = ImageDraw.Draw(img)

# 文件夹：标签页 + 主体，两段都填白，拼成一个整体
WHITE = (255, 255, 255, 255)
d.rounded_rectangle([212, 296, 212 + 300, 420], radius=42, fill=WHITE)
d.rounded_rectangle([212, 372, 812, 786], radius=58, fill=WHITE)

# 镂空加号（用底板渐变里对应的深蓝，近似取中段色）
BLUE = (38, 92, 216, 255)
cx, cy = 512, 596
arm, thick = 118, 56
d.rounded_rectangle([cx - thick // 2, cy - arm, cx + thick // 2, cy + arm],
                    radius=thick // 2, fill=BLUE)
d.rounded_rectangle([cx - arm, cy - thick // 2, cx + arm, cy + thick // 2],
                    radius=thick // 2, fill=BLUE)

img.save("app.ico",
         sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
img.resize((256, 256), Image.LANCZOS).save("_icon_preview.png")
print("icon ok")
