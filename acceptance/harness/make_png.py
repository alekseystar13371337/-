from PIL import Image, ImageDraw
path = "C:\\Users\\PS-WORK\\.deepai-code\\scratch\\2026-11-25-310103eb\\acc\\results\\ui-upload.png"
im = Image.new("RGB", (320, 200), (245, 245, 245))
draw = ImageDraw.Draw(im)
draw.rectangle((10, 10, 310, 190), outline=(20, 60, 120), width=3)
draw.text((30, 90), "SportAdmin UI test", fill=(20, 20, 20))
im.save(path, "PNG")
print("saved", path)