"""Önce HF lisansını kabul edin ve `hf auth login` çalıştırın."""
import torch
from sentence_transformers import SentenceTransformer

dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float32
model = SentenceTransformer(
    "BILGEM-AI/Bilge-embedding-1B", trust_remote_code=True,
    model_kwargs={"dtype": dtype},
)
texts = ["Yarınki toplantı ertelendi.", "Yarın planlanan görüşme başka güne alındı."]
vectors = model.encode(texts, prompt_name="sts", normalize_embeddings=True)
print("Kosinüs benzerliği:", float(vectors[0] @ vectors[1]))

documents = [
    "Toplantı salonunun kliması soğutmuyor; teknik servis çağrıldı.",
    "Yeni çalışan için bilgisayar satın alınacak.",
    "Aralık ayı yemek listesi yayımlandı.",
    "Tedarikçiden revize fiyat teklifi bekleniyor.",
    "Yıllık izin başvurusu yöneticinin onayında.",
]
query = model.encode_query(["Salondaki soğutma arızası nasıl çözülüyor?"], normalize_embeddings=True)
docs = model.encode_document(documents, normalize_embeddings=True)
scores = query @ docs.T
best = int(scores[0].argmax())
print("En ilgili belge:", documents[best], "Skor:", float(scores[0, best]))
