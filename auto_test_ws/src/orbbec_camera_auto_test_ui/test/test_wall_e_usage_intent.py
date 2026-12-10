import pytest

from orbbec_camera_auto_test_ui.wall_e_usage_intent import usage_request


STREAM_TOGGLE = "stream_toggle_stress_test"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("怎么使用开关流压测", (STREAM_TOGGLE, None, None)),
        ("怎么使用开关流压测？我想用网页界面。", (STREAM_TOGGLE, "web_ui", None)),
        ("如何用命令行跑开关流压测", (STREAM_TOGGLE, "cli", None)),
        ("ROS 1 开关流压测怎么用命令行？", (STREAM_TOGGLE, "cli", "1")),
        ("请问，如何在 Web UI 中配置 ROS 2 的开关流压测？", (STREAM_TOGGLE, "web_ui", "2")),
        ("如何在网页版中使用开关流压测？", (STREAM_TOGGLE, "web_ui", None)),
        ("传输延迟测试怎么用", ("framework/transport_latency", None, None)),
        ("怎么使用性能压测", ("framework/performance", None, None)),
        ("框架重启测试如何运行", ("framework/restart", None, None)),
        ("Launch 重启出流检查如何运行", ("launch_restart_stream_check", None, None)),
    ],
)
def test_recognizes_a_specific_tool_usage_question(question, expected):
    assert usage_request(question, []) == expected


def test_interface_followup_inherits_latest_tool_and_ros_version():
    history = [
        {"role": "user", "content": "之前的项目使用 ROS 2"},
        {"role": "user", "content": "怎么使用 ROS 1 开关流压测？"},
        {"role": "assistant", "content": "你想用网页还是命令行？"},
        {"role": "user", "content": "用命令行"},
        {"role": "assistant", "content": "命令行操作步骤"},
    ]
    assert usage_request("我要用ui", history) == (STREAM_TOGGLE, "web_ui", "1")
    assert usage_request("我要用ui", history + [{"role": "user", "content": "怎么导出日志？"}]) is None


@pytest.mark.parametrize(
    "question",
    [
        "我要用ui",
        "帮我用ui运行开关流压测",
        "怎么使用开关流压测？请启动测试。",
        "开关流压测运行失败，怎么排查？",
        "怎么修改开关流压测脚本？",
        "怎么使用 ROS 1 和 ROS 2 的开关流压测？",
        '怎么使用开关流压测\n\n[WALL-E 附加资料 v1]\n{"feedback":{"id":"1"}}',
    ],
)
def test_ambiguous_or_operational_questions_keep_normal_routing(question):
    assert usage_request(question, []) is None


def test_media_in_previous_turn_breaks_topic_inheritance():
    assert usage_request("我要用ui", [{"role": "user", "content": [{"type": "image_url", "image_url": {}}]}]) is None
