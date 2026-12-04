"""常见应用包名 -> 中文名映射。查不到的直接显示包名。"""

KNOWN_APPS: dict[str, str] = {
    # 社交 / 内容
    "com.tencent.mm": "微信",
    "com.tencent.mobileqq": "QQ",
    "com.sina.weibo": "微博",
    "com.xingin.xhs": "小红书",
    "com.ss.android.ugc.aweme": "抖音",
    "com.smile.gifmaker": "快手",
    "tv.danmaku.bili": "哔哩哔哩",
    "com.zhihu.android": "知乎",
    "com.ss.android.article.news": "今日头条",
    "com.taou.maimai": "脉脉",
    "com.sina.heimao": "黑猫投诉",
    "com.larus.nova": "豆包",
    "com.tencent.hunyuan.app.chat": "腾讯元宝",
    "com.microsoft.bing": "Bing",
    # 电商 / 生活
    "com.taobao.taobao": "淘宝",
    "com.taobao.idlefish": "闲鱼",
    "com.tmall.wireless": "天猫",
    "com.jingdong.app.mall": "京东",
    "com.xunmeng.pinduoduo": "拼多多",
    "com.achievo.vipshop": "唯品会",
    "com.sankuai.meituan": "美团",
    "me.ele": "饿了么",
    "com.dianping.v1": "大众点评",
    "com.wudaokou.hippo": "盒马",
    "com.ziroom.ziroomcustomer": "自如",
    "com.ctrip.ctrip": "携程",
    "com.tongcheng.android": "同程旅行",
    "com.MobileTicket": "铁路12306",
    "com.vmall.client": "华为商城",
    # 金融
    "com.eg.android.AlipayGphone": "支付宝",
    "com.unionpay": "云闪付",
    "com.chinamworld.bocmbci": "中国银行",
    "com.android.bankabc": "农业银行",
    "com.bankcomm.Bankcomm": "交通银行",
    "com.bankcomm.maidanba": "买单吧",
    "com.cmbchina.ccd.pluto.cmbActivity": "招商银行",
    "cmb.pb": "招商银行",
    # 影音
    "com.netease.cloudmusic": "网易云音乐",
    "com.tencent.qqmusic": "QQ音乐",
    "com.qiyi.video": "爱奇艺",
    "com.tencent.qqlive": "腾讯视频",
    "com.youku.phone": "优酷",
    "com.hunantv.imgo.activity": "芒果TV",
    "com.duowan.kiwi": "虎牙直播",
    "com.douyu.dy": "斗鱼",
    # 工具 / 出行
    "com.autonavi.minimap": "高德地图",
    "com.baidu.BaiduMap": "百度地图",
    "com.quark.browser": "夸克",
    "com.UCMobile": "UC浏览器",
    "com.baidu.searchbox": "百度",
    "com.baidu.netdisk": "百度网盘",
    "com.apkpure.aegon": "APKPure",
    "com.taptap": "TapTap",
    # 求职 / 企业
    "com.job.android": "智联招聘",
    "com.hpbr.bosszhipin": "BOSS直聘",
    "com.lietou.mishu": "猎聘秘书",
    "com.aikuai.ecloud": "爱快云",
    # 系统 / 其他
    "com.huawei.phoneservice": "华为服务",
    "com.android.emergency": "紧急信息",
    "com.netease.gl": "网易游戏",
    "com.tencent.tgclub": "腾讯游戏社区",
}


def app_label(pkg: str) -> str:
    return KNOWN_APPS.get(pkg, pkg)
