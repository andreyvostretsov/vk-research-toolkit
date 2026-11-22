import pandas as pd

from src.stages import StageContext, run_stages


def test_stages_run_in_requested_order():
    calls = []

    def first(frame, context):
        calls.append("first")
        frame = frame.copy()
        frame["first"] = 1
        return frame

    def second(frame, context):
        calls.append("second")
        frame = frame.copy()
        frame["second"] = 2
        return frame

    context = StageContext(profile=None, embeddings=None, random_state=42)
    result = run_stages(
        pd.DataFrame({"text": ["x"]}),
        ["second", "first"],
        context,
        registry={"first": first, "second": second},
    )
    assert calls == ["second", "first"]
    assert list(result.columns) == ["text", "second", "first"]
