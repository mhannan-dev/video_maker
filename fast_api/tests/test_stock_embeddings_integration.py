"""Real local model only; never calls DeepSeek or stock providers."""
import pytest

from pipeline.paths import PROJECT_ROOT
from pipeline.stock_embeddings import LocalEmbedder, VectorIndex, embedding_ready

pytestmark = pytest.mark.integration


def test_local_multilingual_embeddings_rank_actual_meaning(tmp_path):
    if not embedding_ready(PROJECT_ROOT):
        pytest.skip("Prepare the optional local stock embedding model first")
    encoder = LocalEmbedder(PROJECT_ROOT)
    index = VectorIndex(tmp_path/"index.sqlite3",encoder)
    documents = {"waves":"Ocean waves breaking on a sandy beach",
                 "mountains":"Snow covered mountain peaks and alpine skiing"}
    english = index.search("Waves rolling onto the seashore",documents)
    bangla = index.search("সমুদ্রের ঢেউ সৈকতে আছড়ে পড়ছে",documents)
    assert english["waves"] > english["mountains"]
    assert bangla["waves"] > bangla["mountains"]
