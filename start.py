"""On Kampüs'ü çift tıklamaya yakın bir akışla başlatmak için küçük çalıştırıcı."""

import uvicorn


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)

