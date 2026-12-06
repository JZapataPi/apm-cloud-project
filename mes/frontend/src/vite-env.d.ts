/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the FastAPI backend. Empty = same origin (nginx proxies /api). */
  readonly VITE_API_URL?: string;
  /** SCADA Node-RED dashboard URL shown in Configuración. */
  readonly VITE_SCADA_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
