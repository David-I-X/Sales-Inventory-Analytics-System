from typing import Tuple


class NLPService:
    """
    Lazy-loading NLP service.
    Order of intent resolution:
    1. Fast sub-ms keyword rules.
    2. Optional SentenceTransformer embeddings (if requirements-nlp.txt is installed).
    3. Lightweight TF-IDF char n-gram fallback using scikit-learn.
    """
    def __init__(self):
        self.model_name = "paraphrase-multilingual-MiniLM-L12-v2"
        self._model = None
        self._ready = False
        self._backend = None  # "st" | "tfidf"
        self._tfidf_vectorizer = None
        self._tfidf_intent_matrices = {}

        self.intents = {
            "invoice_request": [
                "necesito una factura", "quiero facturar esto", "me das la factura",
                "cómo descargo mi factura", "facturación", "facturar servicio"
            ],
            "sales_inquiry": [
                "cuánto cuesta", "tienen disponibilidad", "quiero comprar", "precio", "cotización", "información de servicio"
            ],
            "support": [
                "tengo un problema", "no funciona", "ayuda", "soporte técnico", "está roto", "me falla la alarma", "GPS desconectado"
            ]
        }

        self.intent_embeddings = {}

    def _ensure_loaded(self):
        if self._ready:
            return
        # 1. Try optional dense embeddings backend
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)

            for intent, phrases in self.intents.items():
                self.intent_embeddings[intent] = self._model.encode(phrases)

            self._backend = "st"
            self._ready = True
            return
        except ImportError:
            pass

        # 2. Lightweight TF-IDF char_wb n-gram fallback (scikit-learn)
        from sklearn.feature_extraction.text import TfidfVectorizer

        corpus = [phrase for phrases in self.intents.values() for phrase in phrases]
        self._tfidf_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        self._tfidf_vectorizer.fit(corpus)
        self._tfidf_intent_matrices = {
            intent: self._tfidf_vectorizer.transform(phrases)
            for intent, phrases in self.intents.items()
        }
        self._backend = "tfidf"
        self._ready = True

    def classify_intent(self, text: str) -> Tuple[str, float]:
        text_lower = text.lower()

        # Fast rule-based keyword matching (instant sub-ms response)
        if any(w in text_lower for w in ["factura", "facturar", "cufe", "cobro"]):
            return "invoice_request", 0.95
        if any(w in text_lower for w in ["precio", "cuesta", "cotización", "cotizacion", "comprar", "costo"]):
            return "sales_inquiry", 0.92
        if any(w in text_lower for w in ["problema", "ayuda", "soporte", "fallo", "desconectado", "roto"]):
            return "support", 0.88

        # Fallback to SentenceTransformer embeddings or lightweight TF-IDF
        try:
            self._ensure_loaded()
            from sklearn.metrics.pairwise import cosine_similarity
            import numpy as np

            if self._backend == "st":
                text_emb = self._model.encode([text])
                best_intent = "unknown"
                best_score = 0.0

                for intent, ref_embs in self.intent_embeddings.items():
                    scores = cosine_similarity(text_emb, ref_embs)[0]
                    max_score = float(np.max(scores))
                    if max_score > best_score:
                        best_score = max_score
                        best_intent = intent

                if best_score < 0.4:
                    return "unknown", best_score

                return best_intent, best_score

            # TF-IDF char n-gram cosine similarity
            text_vec = self._tfidf_vectorizer.transform([text_lower])
            best_intent = "unknown"
            best_score = 0.0

            for intent, ref_matrix in self._tfidf_intent_matrices.items():
                scores = cosine_similarity(text_vec, ref_matrix)[0]
                max_score = float(np.max(scores))
                if max_score > best_score:
                    best_score = max_score
                    best_intent = intent

            if best_score < 0.35:
                return "unknown", best_score

            return best_intent, best_score
        except Exception:
            return "unknown", 0.0


# Singleton
nlp_service = NLPService()
