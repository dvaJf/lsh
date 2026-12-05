from lsh_engine import (
    MinHash,
    MinHashLSH,
    RandomProjectionLSH,
    get_shingles,
    jaccard_similarity,
    cosine_similarity,
    exact_search,
    evaluate,
)


def test_shingles_and_jaccard():
    """Проверка разбиения на шинглы и коэффициента Жаккара."""
    assert get_shingles("алгоритмы и структуры данных", k=2) == {"алгоритмы и", "и структуры", "структуры данных"}
    assert round(jaccard_similarity({"раз", "два", "три"}, {"два", "три", "четыре"}), 2) == 0.5
    assert jaccard_similarity({"раз"}, set()) == 0.0


def test_minhash_signature():
    """Проверка детерминированности и близости MinHash-сигнатур."""
    mh = MinHash(num_hashes=64, seed=42)
    s1 = get_shingles("быстрый поиск похожих текстов на python", k=2)
    s2 = get_shingles("быстрый поиск похожих документов на python", k=2)
    p1 = mh.compute_signature(s1)
    p2 = mh.compute_signature(s2)
    assert len(p1) == 64
    assert p1 == mh.compute_signature(s1)
    assert sum(1 for x, y in zip(p1, p2) if x == y) > 20


def test_minhash_lsh():
    """Проверка поиска дубликата в MinHashLSH."""
    index = MinHashLSH(b=16, r=4, seed=42)
    t1 = "машинное обучение и анализ больших данных в современных системах"
    t2 = "машинное обучение и анализ больших данных в интеллектуальных системах"
    t3 = "рецепт вкусного яблочного пирога"
    index.insert("1", get_shingles(t1, k=2))
    index.insert("2", get_shingles(t2, k=2))
    index.insert("3", get_shingles(t3, k=2))
    ids = [r["id"] for r in index.query(get_shingles(t1, k=2), threshold=0.5)]
    assert "1" in ids and "2" in ids and "3" not in ids


def test_random_projection_lsh():
    """Проверка косинусного сходства и поиска векторов в RandomProjectionLSH."""
    assert round(cosine_similarity([1, 0], [1, 0]), 2) == 1.0
    assert round(cosine_similarity([1, 0], [0, 1]), 2) == 0.0
    rp = RandomProjectionLSH(dim=4, num_tables=10, num_bits=4, seed=42)
    rp.insert("v1", [1.0, 0.0, 0.0, 0.0])
    rp.insert("v2", [0.98, 0.15, 0.0, 0.0])
    rp.insert("v3", [0.0, 0.0, 1.0, 0.0])
    ids = [r["id"] for r in rp.query([1.0, 0.05, 0.0, 0.0], threshold=0.8)]
    assert "v1" in ids and "v2" in ids and "v3" not in ids


def test_exact_search_and_evaluate():
    """Проверка полного перебора и расчёта метрик."""
    docs = {
        "1": {"shingles": {"a b", "b c"}, "metadata": {}},
        "2": {"shingles": {"x y", "y z"}, "metadata": {}},
    }
    res = exact_search(docs, {"a b", "b c"}, threshold=0.8)
    assert len(res) == 1 and res[0]["id"] == "1"
    m = evaluate(res, res, time_lsh_ms=1.0, time_exact_ms=5.0)
    assert m["recall"] == 1.0 and m["precision"] == 1.0 and m["speedup"] == 5.0
