"""입력칸에 붙인 그림: data URL 풀기 · AI 도구 gxw_user_images"""
import base64

import app


def test_pasted_images_are_decoded_and_served_to_the_agent():
    png = base64.b64encode(b"\x89PNG fake").decode()
    imgs = app.Api._decode_images([f"data:image/png;base64,{png}", "data:text/html;base64,AAAA", "nope", None])
    assert imgs == [(b"\x89PNG fake", "image/png")]
    assert app.Api._decode_images("x") == [] and len(app.Api._decode_images([f"data:image/png;base64,{png}"] * 9)) == 4

    import agenttools

    class FakeApi:
        _user_imgs = imgs

    class T(agenttools.AgentTools if hasattr(agenttools, "AgentTools") else object):
        def __init__(self):
            self.api = FakeApi()
    fn = next(getattr(c, "gxw_user_images") for c in vars(agenttools).values() if isinstance(c, type) and hasattr(c, "gxw_user_images"))
    t = T()
    assert fn(t, {})["_image"] == imgs[0] and "1/1" in fn(t, {"n": 5})["text"]
    assert any(x[0] == "gxw_user_images" for x in agenttools.AGENT_TOOLS)
