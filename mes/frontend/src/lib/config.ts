/** Base URL of the API. Empty string = same origin (nginx or the Vite dev proxy forwards /api). */
export const API_BASE = (import.meta.env.VITE_API_URL ?? '').trim().replace(/\/+$/, '');

/** SCADA Node-RED dashboard (only used as a link; the MES never controls the line). */
export const SCADA_URL = (import.meta.env.VITE_SCADA_URL ?? '').trim() || 'http://localhost:1880';

export const PLANT_TIME_ZONE = 'America/Bogota';
export const LOCALE = 'es-CO';

export const TENANT_NAME = 'Planta la Hacienda';
