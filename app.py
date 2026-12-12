"""Hugging Face Spaces (Gradio + FastAPI) entry point for CrowdShield AI."""

from __future__ import annotations

import os

import gradio as gr
import uvicorn
from starlette.routing import Mount

from src.api.main import app as fastapi_app

with gr.Blocks(title="CrowdShield AI — Tactical Command Center") as demo:
    gr.Markdown(
        "# CrowdShield AI — Predictive Crowd Dynamics & Stampede Early-Warning\n"
        "The full **3D Spatial Command Center React HUD** is served at `/` alongside FastAPI `/api/*` and `/ws/*` endpoints."
    )
    gr.HTML(
        '<div style="margin: 12px 0;">'
        '<a href="/" target="_top" style="display:inline-block;padding:12px 20px;'
        'background:#06b6d4;color:#050811;font-weight:700;border-radius:8px;text-decoration:none;">'
        "Open 3D Tactical HUD (/)"
        "</a></div>"
    )

app = gr.mount_gradio_app(fastapi_app, demo, path="/gradio", ssr_mode=False)

# Ensure the /gradio mount precedes the /{full_path:path} React SPA fallback route
_gradio_mount_idx = next(
    (
        idx
        for idx, route in enumerate(app.router.routes)
        if isinstance(route, Mount) and route.path == "/gradio"
    ),
    None,
)
_spa_idx = next(
    (
        idx
        for idx, route in enumerate(app.router.routes)
        if getattr(route, "path", None) == "/{full_path:path}"
    ),
    None,
)
if _gradio_mount_idx is not None and _spa_idx is not None and _gradio_mount_idx > _spa_idx:
    _gradio_route = app.router.routes.pop(_gradio_mount_idx)
    app.router.routes.insert(_spa_idx, _gradio_route)


if __name__ == "__main__":
    port = int(os.getenv("PORT", os.getenv("GRADIO_SERVER_PORT", "7860")))
    uvicorn.run(app, host="0.0.0.0", port=port, proxy_headers=True, forwarded_allow_ips="*")
