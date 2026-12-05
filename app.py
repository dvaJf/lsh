import math
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import uvicorn

from lsh_engine import (
    MinHashLSH,
    RandomProjectionLSH,
    get_shingles,
    exact_search,
    exact_search_vectors,
    evaluate,
    load_docs,
    generate_vector_dataset,
)

docs = []
lsh = None
b = 16
r = 4
k_shingle = 2

vec_items = []
rp_lsh = None
rp_tables = 8
rp_bits = 6
rp_dim = 16


def build_index():
    """Строит индекс MinHash LSH по коллекции документов."""
    global lsh
    lsh = MinHashLSH(b=b, r=r)
    for d in docs:
        sh = get_shingles(d["text"], k=k_shingle)
        meta = {
            "title": d["title"],
            "text": d["text"],
            "category": d.get("category", "Общее"),
            "type": d.get("type", "Оригинал"),
        }
        lsh.insert(d["id"], sh, metadata=meta)


def build_rp_index():
    """Строит индекс Random Projection LSH по коллекции векторов."""
    global rp_lsh, rp_dim
    if len(vec_items) > 0:
        rp_dim = len(vec_items[0]["vector"])
    rp_lsh = RandomProjectionLSH(dim=rp_dim, num_tables=rp_tables, num_bits=rp_bits)
    for v in vec_items:
        meta = {
            "title": v["title"],
            "cluster": v.get("cluster", "Кластер"),
            "vector": v["vector"],
        }
        rp_lsh.insert(v["id"], v["vector"], metadata=meta)


def get_scurve_points(mode="minhash"):
    """Считает точки S-кривой P(s) от 0 до 1 с шагом 0.05."""
    tochki = []
    for i in range(21):
        s = round(i * 0.05, 2)
        if mode == "minhash":
            p = 1.0 - (1.0 - (s ** r)) ** b
        else:
            p_bit = 1.0 - math.acos(min(1.0, max(-1.0, s))) / math.pi
            p = 1.0 - (1.0 - (p_bit ** rp_bits)) ** rp_tables
        tochki.append({"s": s, "p": round(p, 4)})
    return tochki


@asynccontextmanager
async def lifespan(app: FastAPI):
    global docs, vec_items
    docs = load_docs()
    build_index()
    vec_items = generate_vector_dataset(num_clusters=10, per_cluster=50, dim=rp_dim)
    build_rp_index()
    yield


app = FastAPI(title="Поиск LSH", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


class QueryTextRequest(BaseModel):
    query_text: str = ""
    threshold: float = 0.6


class RebuildRequest(BaseModel):
    b: int = 16
    r: int = 4
    k_shingle: int = 2


class QueryVectorRequest(BaseModel):
    vector_text: str = ""
    threshold: float = 0.6


class RebuildRPRequest(BaseModel):
    num_tables: int = 8
    num_bits: int = 6


@app.get("/")
def home():
    return FileResponse("templates/index.html")


@app.get("/api/state")
def get_state():
    """Возвращает начальное состояние индексов и параметры."""
    primer_teksta = ""
    if len(docs) > 0:
        primer_teksta = docs[0]["text"]

    primer_vektora = ""
    if len(vec_items) > 0:
        spisok = []
        for x in vec_items[0]["vector"]:
            spisok.append(str(x))
        primer_vektora = ", ".join(spisok)

    return {
        "minhash": {
            "params": {"b": b, "r": r, "k_shingle": k_shingle, "threshold": 0.6},
            "doc_count": len(docs),
            "sample_text": primer_teksta,
            "scurve": get_scurve_points("minhash"),
        },
        "rp": {
            "params": {"num_tables": rp_tables, "num_bits": rp_bits, "dim": rp_dim, "threshold": 0.6},
            "vec_count": len(vec_items),
            "sample_vector": primer_vektora,
            "scurve": get_scurve_points("rp"),
        },
    }


@app.post("/api/minhash/query")
def search_text(req: QueryTextRequest):
    """Сравнивает MinHash LSH и полный перебор по текстовому запросу."""
    zapros = req.query_text.strip()
    if not zapros and len(docs) > 0:
        zapros = docs[0]["text"]

    sh = get_shingles(zapros, k=k_shingle)

    t0 = time.perf_counter()
    lsh_res, sled = lsh.query_with_trace(sh, threshold=req.threshold)
    t_lsh = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    exact_res = exact_search(lsh.documents, sh, threshold=req.threshold)
    t_exact = (time.perf_counter() - t1) * 1000

    metriki = evaluate(lsh_res, exact_res, t_lsh, t_exact)

    return {
        "metrics": metriki,
        "lsh_results": lsh_res[:100],
        "exact_results": exact_res[:100],
        "trace": sled,
        "scurve": get_scurve_points("minhash"),
    }


@app.post("/api/minhash/rebuild")
def rebuild(req: RebuildRequest):
    """Перестраивает индекс MinHash LSH с новыми параметрами b, r, k."""
    global b, r, k_shingle
    b = req.b
    r = req.r
    k_shingle = req.k_shingle
    build_index()
    return {"status": "ok", "scurve": get_scurve_points("minhash")}


@app.post("/api/rp/query")
def search_vector(req: QueryVectorRequest):
    """Сравнивает Random Projection LSH и полный перебор по вектору."""
    tekst = req.vector_text.strip()
    if not tekst and len(vec_items) > 0:
        q = vec_items[0]["vector"]
    else:
        q = []
        chasti = tekst.replace(";", ",").split(",")
        for ch in chasti:
            ch = ch.strip()
            if ch:
                try:
                    q.append(float(ch))
                except ValueError:
                    raise HTTPException(status_code=400, detail="Введите числа через запятую")

    if len(q) != rp_dim:
        raise HTTPException(status_code=400, detail=f"Нужно {rp_dim} чисел, получено {len(q)}")

    t0 = time.perf_counter()
    lsh_res, sled = rp_lsh.query_with_trace(q, threshold=req.threshold)
    t_lsh = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    exact_res = exact_search_vectors(rp_lsh.vectors, q, threshold=req.threshold)
    t_exact = (time.perf_counter() - t1) * 1000

    metriki = evaluate(lsh_res, exact_res, t_lsh, t_exact)

    return {
        "metrics": metriki,
        "lsh_results": lsh_res[:100],
        "exact_results": exact_res[:100],
        "trace": sled,
        "scurve": get_scurve_points("rp"),
    }


@app.post("/api/rp/rebuild")
def rebuild_rp(req: RebuildRPRequest):
    """Перестраивает индекс Random Projection LSH."""
    global rp_tables, rp_bits
    rp_tables = req.num_tables
    rp_bits = req.num_bits
    build_rp_index()
    return {"status": "ok", "scurve": get_scurve_points("rp")}


@app.get("/api/documents")
def get_documents(search: str = ""):
    """Возвращает список документов с простым фильтром по строке."""
    s = search.lower().strip()
    spisok = []
    for d in docs:
        if s:
            if s not in d["title"].lower() and s not in d["text"].lower():
                continue
        spisok.append({
            "id": d["id"],
            "title": d["title"],
            "text": d["text"],
        })
    return {"total": len(spisok), "items": spisok[:200]}


@app.get("/api/vectors")
def get_vectors(search: str = ""):
    """Возвращает список векторов с простым фильтром по названию."""
    s = search.lower().strip()
    spisok = []
    for v in vec_items:
        if s:
            if s not in v["title"].lower():
                continue
        spisok.append({
            "id": v["id"],
            "title": v["title"],
            "vector": v["vector"],
        })
    return {"total": len(spisok), "items": spisok[:200]}


if __name__ == "__main__":
    print("Запуск сервера: http://127.0.0.1:5000")
    uvicorn.run("app:app", host="127.0.0.1", port=5000, reload=False)
