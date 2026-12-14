"""Gerçek posta için parçalı embedding; embedding önbelleğini diske yazmaz."""
from __future__ import annotations

import re
import numpy as np

from .matchers import match_text


def token_chunks(text, model, prompt, budget=512, overlap=64):
    tokens = model.tokenizer.encode(text, add_special_tokens=False)
    prompt_size = len(model.tokenizer.encode(model.prompts[prompt], add_special_tokens=True))
    budget = min(budget, model.max_seq_length - prompt_size - 16)
    if budget <= overlap:
        raise ValueError("Model token sınırı parçalama için yetersiz.")
    chunks = []
    for start in range(0, len(tokens), budget - overlap):
        chunk = model.tokenizer.decode(tokens[start:start + budget], skip_special_tokens=True)
        # Yeniden tokenizasyonun limitin altında olduğunu gerçekten doğrula.
        if len(model.tokenizer.encode((model.prompts[prompt] + chunk).strip())) > model.max_seq_length:
            raise ValueError("Parça model token sınırını aşıyor.")
        chunks.append(chunk)
        if start + budget >= len(tokens):
            break
    return chunks or [text]


class MailboxMatcher:
    key = "bilge"

    def __init__(self, emails, model, prompt, progress=None):
        self.vec = {}
        self.chunk_counts = {}
        for n, email in enumerate(emails):
            # İzleme URL'lerinin gövde anlamını bastırmasını azaltır; kaynak korunur.
            text = re.sub(r"https?://\S+", " ", match_text(email))
            chunks = token_chunks(text, model, prompt)
            vectors = model.encode(chunks, prompt_name=prompt, batch_size=1,
                                   normalize_embeddings=True, convert_to_numpy=True,
                                   show_progress_bar=False).astype("float32")
            vector = vectors.mean(axis=0)
            norm = np.linalg.norm(vector)
            if not np.isfinite(norm) or norm == 0:
                raise ValueError("Geçersiz embedding; skor üretilmedi.")
            self.vec[email["id"]] = vector / norm
            self.chunk_counts[email["id"]] = len(chunks)
            if progress:
                progress((n + 1) / len(emails))

    def prepare(self, emails):
        if any(e["id"] not in self.vec for e in emails):
            raise ValueError("Kodlanmamış e-posta.")

    def sim(self, a, b):
        return float(np.clip(self.vec[a] @ self.vec[b], -1, 1))
