// VITA-Link Frontend -> Backend Endpoint Config (Vercel / Render / Localhost)
//
// 1. Saat dijalankan lokal (python server.py) atau full-stack di Render:
//    Biarkan kosong (""). Frontend otomatis memakai origin halaman saat ini.
//
// 2. Saat Frontend di-deploy di Vercel (*.vercel.app):
//    Isi VITALINK_BACKEND_URL dengan URL HTTPS Backend Anda (Render atau Cloudflare Tunnel),
//    contoh: window.VITALINK_BACKEND_URL = "https://vita-link-kel16.onrender.com";
//
//    Tips pameran: Anda juga bisa mengganti backend secara instan lewat URL tanpa redeploy:
//    https://nama-project.vercel.app/?api=https://xxxx.trycloudflare.com
//    (Untuk reset override: ?api=reset)

window.VITALINK_BACKEND_URL = "";

window.resolveVitalinkEndpoints = function () {
    const params = new URLSearchParams(window.location.search);
    const queryApi = params.get("api");
    if (queryApi) {
        if (queryApi.toLowerCase() === "reset") {
            localStorage.removeItem("vitalink_backend_url");
        } else if (/^https?:\/\//i.test(queryApi.trim())) {
            localStorage.setItem("vitalink_backend_url", queryApi.trim().replace(/\/+$/, ""));
        }
    }

    const configured = (window.VITALINK_BACKEND_URL || "").trim().replace(/\/+$/, "");
    const saved = (localStorage.getItem("vitalink_backend_url") || "").trim().replace(/\/+$/, "");
    const base = configured || saved;

    if (base) {
        const wsBase = base.replace(/^https:/i, "wss:").replace(/^http:/i, "ws:");
        return { apiBase: base, wsBase: wsBase };
    }

    if (window.location.protocol === "file:" || !window.location.host) {
        return { apiBase: "http://localhost:8000", wsBase: "ws://localhost:8000" };
    }

    const apiBase = `${window.location.protocol}//${window.location.host}`;
    const wsBase = (window.location.protocol === "https:" ? "wss:" : "ws:") + "//" + window.location.host;
    return { apiBase, wsBase };
};
