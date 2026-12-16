"""Reserved strategy entry points. Fail before any I/O."""


def per_page():
    raise NotImplementedError("per-page prediction is reserved for future work")


def multi_step():
    raise NotImplementedError("multi-step prediction is reserved for future work")


def check(strategy):
    if strategy == "per-page":
        per_page()
    elif strategy == "multi-step":
        multi_step()
    elif strategy != "one-shot":
        raise ValueError(f"Unknown strategy {strategy}")
