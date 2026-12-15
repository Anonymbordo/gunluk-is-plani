"""Asistan akışı: bağlam (BİLGE + kurallar) → decoder → doğruluk kontrolü → (gerekirse şablon) → ses."""
from __future__ import annotations

from .context import EventContext
from .decoder import DecoderUnavailable, generate
from .templates import speak_template
from .validate import check


def compose(ctx: EventContext, model: str | None) -> dict:
    """Konuşma metnini üretir. model=None ise doğrudan şablon kullanılır."""
    rec = {"kind": ctx.kind, "context": ctx.to_dict(), "model": model}
    if model:
        try:
            out = generate(ctx, model=model)
            problems = check(out["text"], ctx)
            rec.update(llm_text=out["text"], llm_seconds=out["seconds"], problems=problems)
            if not problems:
                rec.update(text=out["text"], source="llm")
                return rec
        except DecoderUnavailable as exc:
            rec.update(llm_error=str(exc))
    rec.update(text=speak_template(ctx), source="şablon")
    return rec
