from functools import lru_cache

from transformers import AutoModel, AutoTokenizer

from ml.config_loader import load_model_config


@lru_cache
def get_nlp_model_and_tokenizer():
    """Loads the pretrained embedding model once; reused across requests.

    Uses an off-the-shelf pretrained transformer purely for embeddings — no
    fine-tuning has been performed, so embeddings are general-purpose language
    representations, not learned dyslexia/ADHD indicators. See
    ml/nlp/train.py for the (not-yet-runnable) fine-tuning path.
    """
    model_name = load_model_config()["nlp"]["hf_model_name"]
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name)
    model.eval()
    return model, tokenizer
