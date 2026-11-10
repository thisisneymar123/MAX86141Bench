"""Chinese display labels only; protocol and recorded device lines stay ASCII."""

MODES = {
    "三波长原始采集": "wear",
    "660 nm 单波长": "led1",
    "770 nm 单波长": "led2",
    "850 nm 单波长": "led3",
    "LED 关闭暗基线": "dark",
    "远近双电流": "hdr",
}
MODE_LABELS = tuple(MODES)
VIEWS = {"全部波长": None, "660 nm": 1, "770 nm": 2, "850 nm": 3, "LED 关闭": 0}
VIEW_LABELS = tuple(VIEWS)
STATES = {
    "DISCONNECTED": "未连接",
    "CONNECTED / OFF": "已连接 / 供电关闭",
    "STARTING": "准备采集",
    "PROBING": "检查连接与配置",
    "ACQUIRING": "采集中",
    "STOPPING": "正在停机",
    "COMPLETE": "采集完成",
    "INCOMPLETE": "采集未完成",
    "ERROR": "发生错误",
    "STOPPING / WAITING FOR OFF": "正在停机 / 等待供电关闭确认",
    "SIMULATED / disconnected": "模拟数据 / 未连接设备",
    "SIMULATED READY": "模拟就绪 / 未连接设备",
    "SIMULATED ACQUIRING": "模拟采集中 / 未连接设备",
    "SIMULATED COMPLETE": "模拟采集完成 / 未连接设备",
    "SIMULATED STOPPED": "模拟已停止 / 未连接设备",
}


def mode_label(value):
    return next(label for label, mode in MODES.items() if mode == value)


def mode_value(label):
    if label not in MODES: raise ValueError("无效的采集模式")
    return MODES[label]


def view_value(label):
    if label not in VIEWS: raise ValueError("无效的显示波长")
    return VIEWS[label]


def state_label(value): return STATES.get(value, "未知状态")


def power_label(verified, simulated=False):
    if simulated: return "模拟数据 / 未连接设备"
    return "供电关闭已确认" if verified else "供电关闭未确认"
