"""生成程序图标：蓝色圆角底 + 白色铃铛。"""
from PIL import Image, ImageDraw

S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角方形底
d.rounded_rectangle([0, 0, S - 1, S - 1], radius=112, fill=(25, 102, 255, 255))

W = (255, 255, 255, 255)

# 铃顶小圆
d.ellipse([256 - 26, 128, 256 + 26, 180], fill=W)
# 铃身：上半圆
d.pieslice([256 - 118, 150, 256 + 118, 386], start=180, end=360, fill=W)
# 铃身：下半矩形
d.rectangle([256 - 118, 268, 256 + 118, 352], fill=W)
# 底部横杠
d.rounded_rectangle([256 - 148, 352, 256 + 148, 386], radius=17, fill=W)
# 铃舌
d.ellipse([256 - 30, 398, 256 + 30, 458], fill=W)

img.save("app.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
img.resize((256, 256), Image.LANCZOS).save("app_preview.png")
print("icon ok")
