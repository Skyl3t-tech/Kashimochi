"""The fonts offered for lyrics in Settings › Lyrics look (see font_ensure in server.py for their download)."""


# Lyrics fonts, per script: the computer's own (always there), and fonts from Google Fonts (SIL Open Font License;
# Permanent Marker: Apache 2.0) downloaded the first time they're picked. weight: how bold the lyrics are drawn.
def _f(key, label, family, file="", weight=400, stack=""):
    return {"key": key, "label": label, "family": family, "file": file, "weight": weight, "stack": stack}


LYRIC_FONTS = {
    "ja": [_f("sys", "System", "", stack='"Yu Gothic UI", "Meiryo UI", "Hiragino Sans", sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"HGSoeiKakugothicUB", "HG創英角ｺﾞｼｯｸUB", "Meiryo", "Yu Gothic", sans-serif'),
           _f("mplus", "M+ Rounded", "M PLUS Rounded 1c", weight=800),
           _f("zenmaru", "Zen Maru Gothic", "Zen Maru Gothic", "ofl/zenmarugothic/ZenMaruGothic-Bold.ttf", 700),
           _f("dela", "Dela Gothic", "Dela Gothic One", "ofl/delagothicone/DelaGothicOne-Regular.ttf"),
           _f("rocknroll", "RocknRoll", "RocknRoll One", "ofl/rocknrollone/RocknRollOne-Regular.ttf"),
           _f("mochiy", "Mochiy Pop", "Mochiy Pop One", "ofl/mochiypopone/MochiyPopOne-Regular.ttf"),
           _f("shippori", "Shippori Mincho", "Shippori Mincho", "ofl/shipporimincho/ShipporiMincho-Regular.ttf"),
           _f("zenold", "Zen Old Mincho", "Zen Old Mincho", "ofl/zenoldmincho/ZenOldMincho-Regular.ttf"),
           _f("yuji", "Yuji Syuku (brush)", "Yuji Syuku", "ofl/yujisyuku/YujiSyuku-Regular.ttf"),
           _f("klee", "Klee (handwritten)", "Klee One", "ofl/kleeone/KleeOne-Regular.ttf"),
           _f("hachimaru", "Hachi Maru Pop", "Hachi Maru Pop", "ofl/hachimarupop/HachiMaruPop-Regular.ttf"),
           _f("dot", "DotGothic16 (pixel)", "DotGothic16", "ofl/dotgothic16/DotGothic16-Regular.ttf")],
    "ko": [_f("sys", "System", "", stack='"Malgun Gothic", "Apple SD Gothic Neo", sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"Malgun Gothic", "Apple SD Gothic Neo", sans-serif'),
           _f("blackhan", "Black Han Sans", "Black Han Sans", "ofl/blackhansans/BlackHanSans-Regular.ttf"),
           _f("dohyeon", "Do Hyeon", "Do Hyeon", "ofl/dohyeon/DoHyeon-Regular.ttf"),
           _f("jua", "Jua (rounded)", "Jua", "ofl/jua/Jua-Regular.ttf"),
           _f("sunflower", "Sunflower", "Sunflower", "ofl/sunflower/Sunflower-Bold.ttf", 700),
           _f("myeongjo", "Nanum Myeongjo", "Nanum Myeongjo", "ofl/nanummyeongjo/NanumMyeongjo-Regular.ttf"),
           _f("yeonsung", "Yeon Sung (brush)", "Yeon Sung", "ofl/yeonsung/YeonSung-Regular.ttf"),
           _f("pen", "Nanum Pen (handwritten)", "Nanum Pen Script", "ofl/nanumpenscript/NanumPenScript-Regular.ttf"),
           _f("gamja", "Gamja Flower", "Gamja Flower", "ofl/gamjaflower/GamjaFlower-Regular.ttf"),
           _f("gaegu", "Gaegu", "Gaegu", "ofl/gaegu/Gaegu-Regular.ttf"),
           _f("gugi", "Gugi", "Gugi", "ofl/gugi/Gugi-Regular.ttf")],
    "zh": [_f("sys", "System", "", stack='"Microsoft YaHei", "Microsoft JhengHei", "PingFang SC", sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"Microsoft JhengHei", "Microsoft YaHei", "PingFang TC", sans-serif'),
           _f("qingke", "ZCOOL QingKe (bold)", "ZCOOL QingKe HuangYou", "ofl/zcoolqingkehuangyou/ZCOOLQingKeHuangYou-Regular.ttf"),
           _f("kuaile", "ZCOOL KuaiLe (pop)", "ZCOOL KuaiLe", "ofl/zcoolkuaile/ZCOOLKuaiLe-Regular.ttf"),
           _f("xiaowei", "ZCOOL XiaoWei (serif)", "ZCOOL XiaoWei", "ofl/zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf"),
           _f("mashan", "Ma Shan Zheng (brush)", "Ma Shan Zheng", "ofl/mashanzheng/MaShanZheng-Regular.ttf"),
           _f("zhimang", "Zhi Mang Xing (cursive)", "Zhi Mang Xing", "ofl/zhimangxing/ZhiMangXing-Regular.ttf"),
           _f("longcang", "Long Cang (handwritten)", "Long Cang", "ofl/longcang/LongCang-Regular.ttf"),
           _f("liujian", "Liu Jian Mao Cao", "Liu Jian Mao Cao", "ofl/liujianmaocao/LiuJianMaoCao-Regular.ttf")],
    "en": [_f("sys", "System", "", stack='"Segoe UI", "Helvetica Neue", Arial, sans-serif'),
           _f("sysbold", "System bold", "", weight=900, stack='"Arial Black", "Segoe UI Black", "Helvetica Neue", sans-serif'),
           _f("anton", "Anton", "Anton", "ofl/anton/Anton-Regular.ttf"),
           _f("bungee", "Bungee", "Bungee", "ofl/bungee/Bungee-Regular.ttf"),
           _f("fredoka", "Fredoka (rounded)", "Fredoka", "ofl/fredoka/Fredoka%5Bwdth,wght%5D.ttf", 600),
           _f("playfair", "Playfair (serif)", "Playfair Display", "ofl/playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf", 700),
           _f("pacifico", "Pacifico (script)", "Pacifico", "ofl/pacifico/Pacifico-Regular.ttf"),
           _f("caveat", "Caveat (handwritten)", "Caveat", "ofl/caveat/Caveat%5Bwght%5D.ttf", 600),
           _f("marker", "Permanent Marker", "Permanent Marker", "apache/permanentmarker/PermanentMarker-Regular.ttf"),
           _f("pixel", "Press Start (pixel)", "Press Start 2P", "ofl/pressstart2p/PressStart2P-Regular.ttf")],
}
