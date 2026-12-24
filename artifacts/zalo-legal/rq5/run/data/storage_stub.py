"""Local stand-in for Supabase Storage: only the upload and download calls the backend makes."""
from pathlib import Path
from fastapi import FastAPI, Request, Response
app = FastAPI(); ROOT = Path("/data")
@app.post("/storage/v1/object/{path:path}")
async def put(path: str, request: Request):
    form = await request.form() if "multipart" in request.headers.get("content-type", "") else None
    data = await next(v for v in form.values() if hasattr(v, "read")).read() if form else await request.body()
    target = ROOT / path; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
    return {"Key": path, "Id": "local"}
@app.get("/storage/v1/object/{path:path}")
def get(path: str):
    target = ROOT / path
    return Response(target.read_bytes()) if target.is_file() else Response(status_code=404)
