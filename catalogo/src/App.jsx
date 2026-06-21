import React, { useState, useMemo, useEffect, useId, useRef } from 'react';
import * as XLSX from 'xlsx';
import { createPortal } from 'react-dom';
import { Search, ShoppingCart, X, Plus, Minus, Filter, Package, Tag, Layers, TrendingUp, Send, Check, ArrowRight, Image as ImageIcon, LogOut, User, BookOpen, Printer, AlertTriangle, ClipboardList, Eye, RefreshCw, Download, Users } from 'lucide-react';
import usuariosData from './usuarios.json';
// Vite soporta ?raw para importar archivos como string.
// El manual se bundlea con el build — los users lo ven sin necesidad
// de cuenta GitHub ni exponer el repo publicamente.
import manualMarkdown from '../../MANUAL_USUARIO.md?raw';

// Base URL del backend. En dev es '' (Vite proxea /api → localhost:5174).
// En prod se setea VITE_API_URL en Cloudflare Pages → apunta al backend Render.
const API_BASE = import.meta.env.VITE_API_URL || '';
const api = (path) => `${API_BASE}${path}`;
const DEBUG_CATALOGO_BOOT = false;
const STOCK_STALE_DAYS = 2;

const JWT_KEY = 'pop_jwt';
const USER_KEY = 'pop_user';
const DEMO_MODE = import.meta.env.DEV
    && typeof window !== 'undefined'
    && new URLSearchParams(window.location.search).get('demo') === '1';
const DEMO_USER = {
    id: 'demo-local',
    mail: 'demo@dreamco.local',
    nombre: 'Demo local',
    telefono: '',
    admin: true,
    canales: [],
    tipos: [],
    depositos_operador: [1],
};
const DEMO_DEPOSITO = { id: 1, codigo: 'BUENOS_AIRES', nombre: 'DEPOSITO BUENOS AIRES' };

// fetch helper que inyecta Authorization: Bearer <jwt> si hay token en localStorage.
async function authFetch(url, options = {}) {
    const token = localStorage.getItem(JWT_KEY);
    const headers = {
        ...(options.headers || {}),
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
    };
    return fetch(url, { ...options, headers });
}

async function apiCall(path, { method = 'GET', body } = {}) {
    const res = await authFetch(api(path), {
        method,
        headers: body ? { 'Content-Type': 'application/json' } : {},
        body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
        const detail = Array.isArray(data.detail)
            ? data.detail.map(e => e.msg || JSON.stringify(e)).join(' · ')
            : (data.detail || `HTTP ${res.status}`);
        const err = new Error(detail);
        err.status = res.status;
        throw err;
    }
    return data;
}

function descargarXLSX(filas, nombreArchivo) {
    if (!filas.length) return;
    const ws = XLSX.utils.json_to_sheet(filas);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Datos');
    XLSX.writeFile(wb, nombreArchivo);
}

function describeApiError(error) {
    const message = String(error?.message || '').trim();
    if (!message) return 'Ocurrió un error inesperado.';
    if (message === 'Failed to fetch' || /NetworkError/i.test(message)) {
        return 'No se pudo conectar con el backend local. Verificá que backend.py y Vite sigan levantados.';
    }
    if (message === 'HTTP 502') {
        return 'El frontend local no pudo comunicarse con el backend. Verificá que backend.py siga respondiendo en 127.0.0.1:5174.';
    }
    return message;
}

function debugCatalogoBoot(event, payload = {}) {
    if (!DEBUG_CATALOGO_BOOT) return;
    try {
        console.info(`[catalogo-boot] ${event}`, payload);
    } catch {
        // noop
    }
}

async function downloadFile(path, fallbackName) {
    const res = await authFetch(api(path));
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || fallbackName;
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
}

const DATA_URL = null; // embedded below

const SUPABASE_FOTOS_BASE =
  'https://imwpwexzyziurwwhhshu.supabase.co/storage/v1/object/public/pop-fotos';

// CATALOGO se carga en runtime desde /data/stock.json (generado por sulg_sync.py)

const MOTIVOS_PRODUCTO_DEFAULT = [
    'Alta producto',
    'Edicion datos maestros',
    'Correccion categoria/rubro',
    'Carga foto',
    'Correccion operativa',
];

const MOTIVOS_STOCK_DEFAULT = [
    'Ingreso proveedor',
    'Ajuste inventario',
    'Correccion conteo',
    'Rotura / merma',
    'Devolucion',
];

// Marca → color accent (derivados del color predominante del logo oficial
// provisto por Dreamco). 'bg' se aplica al header de la tarjeta y al chip de
// marca en mails/novedades. 'fg' se elige para contrastar con 'bg'.
const MARCA_COLORS = {
    // ARIEL: verde del átomo del logo oficial (no el rojo del wordmark).
    'ARIEL':         { bg: '#00A651', fg: '#FFFFFF', accent: '#2BB673' },
    // MAGISTRAL: amarillo del envase. Texto azul profundo (el del wordmark)
    // para que lea sobre amarillo — blanco sobre amarillo no funciona.
    'MAGISTRAL':     { bg: '#FFCE00', fg: '#003DA6', accent: '#FFE04D' },
    // OKEBON: rojo brillante del tag del logo.
    'OKEBON':        { bg: '#E30613', fg: '#FFFFFF', accent: '#F43F3F' },
    // PLUSBELLE: logo oficial negro puro (minimalista, sin acentos cromáticos).
    'PLUSBELLE':     { bg: '#1A1A1A', fg: '#FFFFFF', accent: '#3D3D3D' },
    // ZORRO: azul navy profundo del wordmark oficial.
    'ZORRO':         { bg: '#11145A', fg: '#FFFFFF', accent: '#2A2E82' },
    // Marcas "Federal": hay 2 variantes con paletas opuestas.
    'GRAN FEDERAL':  { bg: '#E2231A', fg: '#FFFFFF', accent: '#EF4444' },  // rojo saturado
    'FEDERAL':       { bg: '#E2231A', fg: '#FFFFFF', accent: '#EF4444' },  // alias sin "Gran"
    'SUAVE FEDERAL': { bg: '#00A3E0', fg: '#FFFFFF', accent: '#33B8E8' },  // azul cyan brillante
    // Otras marcas nuevas (pueden aparecer al re-categorizar en SULG):
    'CAMPOS VERDES': { bg: '#1A1A1A', fg: '#FFFFFF', accent: '#333333' },  // tipografía negra pura
    'LIMOL':         { bg: '#00AEEF', fg: '#FFFFFF', accent: '#29B7F0' },  // cyan brillante
    'LIMZUL':        { bg: '#003087', fg: '#FFFFFF', accent: '#0041B3' },  // azul navy profundo
    // ACE: naranja vibrante del envase (confirmado por Dreamco).
    'ACE':           { bg: '#ED6F1C', fg: '#FFFFFF', accent: '#F59042' },
    // Default para items sin marca asignada.
    'Sin marca':     { bg: '#424242', fg: '#FFFFFF', accent: '#757575' },
};

// Opciones de formulario del carrito.
// Dias de entrega: el usuario puede seleccionar uno o varios dias
// (ej. ["Lunes", "Miércoles", "Jueves"]). Se persisten como array en el
// estado y se serializan al backend como string joined por ", " en orden
// de semana (no en orden de seleccion).
const DIAS_SEMANA = [
    { key: 'Lunes',     short: 'LUN' },
    { key: 'Martes',    short: 'MAR' },
    { key: 'Miércoles', short: 'MIÉ' },
    { key: 'Jueves',    short: 'JUE' },
    { key: 'Viernes',   short: 'VIE' },
    { key: 'Sábado',    short: 'SÁB' },
    { key: 'Domingo',   short: 'DOM' },
];

const HORAS_FRANJA_OPTIONS = (() => {
    const out = [];
    for (let h = 6; h <= 22; h++) out.push(`${String(h).padStart(2, '0')}:00`);
    return out;
})();

// Tipo → etiqueta corta + color
const TIPO_LABELS = {
    'POP LIVIANO': { label: 'LIV', color: '#0EA5E9' },
    'POP PESADO': { label: 'PES', color: '#DC2626' },
    'MERCHANDISING': { label: 'MERCH', color: '#7C3AED' },
    'PRODUCTO': { label: 'PROD', color: '#059669' },
    'MUESTRAS': { label: 'MUES', color: '#D97706' },
    'ACTIVOS': { label: 'ACT', color: '#4B5563' },
    'ELEM. ACTIVACION PDV': { label: 'ACTIV', color: '#BE185D' },
    'Sin tipo': { label: 'S/T', color: '#9CA3AF' },
};

export default function CatalogoPOP() {
    // Sesion del usuario logueado. JWT + datos del user en localStorage.
    // Se valida al mount contra /api/auth/me; si el JWT expiro, se limpia.
    const [usuario, setUsuario] = useState(() => {
        if (DEMO_MODE) return DEMO_USER;
        try {
            const raw = localStorage.getItem(USER_KEY);
            return raw ? JSON.parse(raw) : null;
        } catch { return null; }
    });
    const [authBooting, setAuthBooting] = useState(() => !DEMO_MODE && Boolean(localStorage.getItem(JWT_KEY)));

    // Al mount: validar sesion contra el backend (chequeo de JWT vivo).
    useEffect(() => {
        if (DEMO_MODE) {
            setAuthBooting(false);
            return;
        }
        const token = localStorage.getItem(JWT_KEY);
        if (!token) return;
        apiCall('/api/auth/me')
            .then(data => { setUsuario(data.user); localStorage.setItem(USER_KEY, JSON.stringify(data.user)); })
            .catch(() => { localStorage.removeItem(JWT_KEY); localStorage.removeItem(USER_KEY); setUsuario(null); })
            .finally(() => setAuthBooting(false));
    }, []);

    const [CATALOGO, setCATALOGO] = useState([]);
    const [cargando, setCargando] = useState(true);
    const [, setErrorCarga] = useState(null);
    const [stockUpdatedAt, setStockUpdatedAt] = useState(null);

    const [query, setQuery] = useState('');
    const [filtroMarca, setFiltroMarca] = useState('Todas');
    const [filtroTipo, setFiltroTipo] = useState('Todos');
    const [filtroCanal, setFiltroCanal] = useState('Todos');
    const [sortBy, setSortBy] = useState('ult. ingreso');
    const [carrito, setCarrito] = useState({});
    const [showCart, setShowCart] = useState(false);
    const [selectedItem, setSelectedItem] = useState(null);
    const [pedidoEnviado, setPedidoEnviado] = useState(false);
    const [enviandoPedido, setEnviandoPedido] = useState(false);
    const [errorPedido, setErrorPedido] = useState(null);
    const [cliente, setCliente] = useState('');              // PDV / DESTINATARIO
    const [notas, setNotas] = useState('');                  // OBSERVACIONES
    const [direccion, setDireccion] = useState('');          // DIRECCION DE ENTREGA
    const [contactoNombre, setContactoNombre] = useState(''); // NOMBRE DE CONTACTO
    const [contactoTel, setContactoTel] = useState('');      // TELEFONO DE CONTACTO
    const [diasEntrega, setDiasEntrega] = useState([]);      // DIAS DE ENTREGA (array de strings, multi-select)
    const [franjaDesde, setFranjaDesde] = useState('');      // FRANJA DESDE (dropdown)
    const [franjaHasta, setFranjaHasta] = useState('');      // FRANJA HASTA (dropdown)
    const [editadoDe, setEditadoDe] = useState('');          // numero_pedido original si viene en modo edit
    const [editError, setEditError] = useState('');
    const [depositos, setDepositos] = useState([]);          // [{id, codigo, nombre}] de depositos activos
    const [depositoSeleccionado, setDepositoSeleccionado] = useState(0);  // 0 = sin elegir todavia (carga async)

    const [novedades, setNovedades] = useState(null);  // {disponible, altas, bajas, cambios_stock, totales, ...} o null si no cargó
    const [showNovedades, setShowNovedades] = useState(false);
    const [showAdminPedidos, setShowAdminPedidos] = useState(false);
    const [showAdminStock, setShowAdminStock] = useState(false);
    const [showAdminWhitelist, setShowAdminWhitelist] = useState(false);
    const [showAlertas, setShowAlertas] = useState(false);
    const [configAlertas, setConfigAlertas] = useState([]);
    const [showPolicy, setShowPolicy] = useState(false);
    const [showManual, setShowManual] = useState(false);

    useEffect(() => {
        // Novedades: primero intentamos el archivo estático (generado por sulg_sync.py
        // y servido por Vite/Cloudflare Pages). Si no existe (proyecto recién clonado),
        // cae al backend. En prod con Render free tier dormido, el estático evita
        // el cold-start de 30s solo para mostrar novedades.
        fetch('/data/diff_latest.json')
            .then(r => r.ok ? r.json() : null)
            .then(data => {
                if (data && data.disponible) {
                    setNovedades(data);
                } else {
                    // Fallback al backend (dev o prod si no hay estático)
                    return fetch(api('/api/diff/latest'))
                        .then(r => r.ok ? r.json() : null)
                        .then(d => { if (d && d.disponible) setNovedades(d); });
                }
            })
            .catch(err => console.warn('No se pudo cargar diff:', err));
    }, []);

    // Modo EDITAR: si el URL tiene ?edit={pedido_id} (link desde el mail del aprobador),
    // levantamos el backup del pedido desde el backend y lo cargamos en el carrito para
    // modificar y reenviar. Requiere CATALOGO cargado para matchear códigos → id.
    useEffect(() => {
        if (CATALOGO.length === 0) return;
        const params = new URLSearchParams(window.location.search);
        const editId = params.get('edit');
        const editToken = params.get('token');
        if (!editId) return;
        if (!editToken) {
            setEditError(`No se encontro token de edicion para el pedido ${editId}.`);
            return;
        }

        setEditError('');
        apiCall(`/api/pedido/${editId}?token=${encodeURIComponent(editToken)}`)
            .then(data => {
                const nuevoCarrito = {};
                for (const it of (data.items || [])) {
                    const match = CATALOGO.find(c => c.c === it.c);
                    if (match) nuevoCarrito[match.id] = it.qty;
                }
                setCarrito(nuevoCarrito);
                setCliente(data.cliente || '');
                setNotas(data.notas || '');
                setDireccion(data.direccion || '');
                setContactoNombre(data.contacto_nombre || '');
                setContactoTel(data.contacto_tel || '');
                // Parsear el string "Lunes, Miércoles" de vuelta a array de claves validas.
                setDiasEntrega((data.dias_entrega || '').split(',').map(s => s.trim()).filter(s => DIAS_SEMANA.some(d => d.key === s)));
                setFranjaDesde(data.franja_desde || '');
                setFranjaHasta(data.franja_hasta || '');
                if (data.deposito_id) setDepositoSeleccionado(Number(data.deposito_id));
                // Marca esta sesion como edicion: el numero_pedido del original
                // (para que el backend lo identifique y marque como 'editado').
                setEditadoDe(data.numero_pedido || '');
                setShowCart(true);
                // Limpiar el param de la URL para que refresh no re-trigger
                window.history.replaceState({}, '', window.location.pathname);
            })
            .catch(err => {
                console.error('No se pudo cargar pedido para editar:', err);
                setEditError(`No se pudo cargar el pedido ${editId} para editar: ${err.message}`);
                window.history.replaceState({}, '', window.location.pathname);
            });
    }, [CATALOGO]);

    // Lista de depositos activos para que el usuario elija el deposito de origen
    // del catalogo (slicer arriba). El backend valida igualmente que el deposito
    // sea valido y este activo cuando se crea el pedido.
    useEffect(() => {
        if (!usuario) return;
        if (DEMO_MODE) {
            setDepositos([DEMO_DEPOSITO]);
            setDepositoSeleccionado(DEMO_DEPOSITO.id);
            return;
        }
        apiCall('/api/depositos')
            .then(data => {
                const items = Array.isArray(data?.items) ? data.items : [];
                debugCatalogoBoot('depositos:ok', {
                    count: items.length,
                    ids: items.map(dep => dep.id),
                    depositoSeleccionadoActual: depositoSeleccionado,
                });
                setDepositos(items);
                if (items.length && !items.some(d => d.id === depositoSeleccionado)) {
                    debugCatalogoBoot('depositos:auto-select', {
                        anterior: depositoSeleccionado,
                        nuevo: items[0].id,
                    });
                    setDepositoSeleccionado(items[0].id);
                }
            })
            .catch(err => {
                debugCatalogoBoot('depositos:error', { message: err?.message || String(err) });
                console.warn('No se pudo cargar /api/depositos:', err);
            });
    }, [usuario]);

    useEffect(() => {
        if (!usuario?.admin) return;
        apiCall('/api/admin/config/alertas')
            .then(data => setConfigAlertas(data.items || []))
            .catch(() => {});
    }, [usuario]);

    // Stock por deposito: la fuente de verdad es Supabase via /api/catalogo/stock.
    // El JSON estatico (stock.json) queda como fallback cuando la API no responde
    // (cold start de Render, sin sesion, etc.) y refleja la sync de SULG -> deposito 1.
    useEffect(() => {
        if (!usuario) {
            debugCatalogoBoot('catalogo:skip-no-user');
            setCATALOGO([]);
            setCargando(false);
            return;
        }
        if (DEMO_MODE) {
            setCargando(true);
            fetch('/data/stock.json')
                .then(r => {
                    if (!r.ok) return null;
                    setStockUpdatedAt(r.headers.get('Last-Modified') || null);
                    return r.json();
                })
                .then(data => {
                    const items = Array.isArray(data) ? data : (data?.items || []);
                    setCATALOGO(items);
                    setErrorCarga(null);
                })
                .catch(err => {
                    console.error('No se pudo cargar /data/stock.json en demo:', err);
                    setErrorCarga(err.message || String(err));
                    setCATALOGO([]);
                })
                .finally(() => setCargando(false));
            return;
        }
        if (!depositoSeleccionado) {
            debugCatalogoBoot('catalogo:wait-deposito');
            setCargando(true);
            return;
        }
        setCargando(true);
        debugCatalogoBoot('catalogo:api-start', { depositoSeleccionado });
        apiCall(`/api/catalogo/stock?deposito_id=${depositoSeleccionado}`)
            .then(data => {
                const items = Array.isArray(data?.items) ? data.items : [];
                debugCatalogoBoot('catalogo:api-ok', {
                    depositoSeleccionado,
                    count: items.length,
                    sample: items.slice(0, 3).map(it => ({ c: it.c, n: it.n })),
                });
                setCATALOGO(items);
                setStockUpdatedAt(data?.stock_updated_at || null);
                setErrorCarga(null);
            })
            .catch(err => {
                debugCatalogoBoot('catalogo:api-error', {
                    depositoSeleccionado,
                    message: err?.message || String(err),
                });
                console.error('No se pudo cargar /api/catalogo/stock:', err);
                setErrorCarga(err.message || String(err));
                // Si justo es deposito 1, intentamos el estatico como ultima red.
                if (Number(depositoSeleccionado) === 1) {
                    debugCatalogoBoot('catalogo:fallback-start', { depositoSeleccionado });
                    fetch('/data/stock.json')
                        .then(r => {
                            if (!r.ok) return null;
                            setStockUpdatedAt(r.headers.get('Last-Modified') || null);
                            return r.json();
                        })
                        .then(data => {
                            if (data) {
                                const items = Array.isArray(data) ? data : (data.items || []);
                                debugCatalogoBoot('catalogo:fallback-ok', {
                                    count: items.length,
                                    sample: items.slice(0, 3).map(it => ({ c: it.c, n: it.n })),
                                });
                                setCATALOGO(items);
                            }
                        })
                        .catch((fallbackErr) => {
                            debugCatalogoBoot('catalogo:fallback-error', {
                                message: fallbackErr?.message || String(fallbackErr),
                            });
                        });
                } else {
                    debugCatalogoBoot('catalogo:clear-non-base', { depositoSeleccionado });
                    setCATALOGO([]);
                }
            })
            .finally(() => setCargando(false));
    }, [usuario, depositoSeleccionado]);

    const totalNovedades = novedades
        ? (novedades.totales?.altas || 0) + (novedades.totales?.bajas || 0) + (novedades.totales?.cambios_stock || 0)
        : 0;

    // Items con stock Y disponibilidad > 0 (los agotados o todos reservados
    // no se muestran — Trade solo ve lo que puede pedir).
    // ACL: admin ve todo. Para no-admin se aplican dos filtros AND:
    //  - canales: si usuario.canales es array no vacio, solo items con canal en la lista.
    //  - tipos:   si usuario.tipos   es array no vacio, solo items con tipo en la lista.
    // Array vacio [] = "sin restriccion" (ve todos los valores de ese campo).
    const disponibles = useMemo(() => {
        const base = CATALOGO.filter(i => (i.s ?? 0) > 0 && (i.a ?? 0) > 0);
        if (!usuario || usuario.admin) return base;
        const canalesAllowed = usuario.canales || [];
        const tiposAllowed = usuario.tipos || [];
        const canalesSet = canalesAllowed.length ? new Set(canalesAllowed) : null;
        const tiposSet = tiposAllowed.length ? new Set(tiposAllowed) : null;
        return base.filter(i => {
            if (canalesSet && !canalesSet.has(i.k || 'SIN CANAL')) return false;
            if (tiposSet && !tiposSet.has(i.t || 'SIN TIPO')) return false;
            return true;
        });
    }, [CATALOGO, usuario]);
    const ocultosSinStock = CATALOGO.length - disponibles.length;

    // Marcas, tipos y canales únicos (solo sobre items visibles para este user)
    const marcas = useMemo(() => ['Todas', ...new Set(disponibles.map(i => i.m))].sort(), [disponibles]);
    const tipos = useMemo(() => ['Todos', ...new Set(disponibles.map(i => i.t))].sort(), [disponibles]);
    const canales = useMemo(() => ['Todos', ...new Set(disponibles.map(i => i.k || 'SIN CANAL'))].sort(), [disponibles]);

    // Filtrado
    const filtered = useMemo(() => {
        let r = disponibles.filter(item => {
            if (filtroMarca !== 'Todas' && item.m !== filtroMarca) return false;
            if (filtroTipo !== 'Todos' && item.t !== filtroTipo) return false;
            if (filtroCanal !== 'Todos' && (item.k || 'SIN CANAL') !== filtroCanal) return false;
            if (query) {
                const q = query.toLowerCase();
                return item.c.toLowerCase().includes(q) ||
                    item.d.toLowerCase().includes(q) ||
                    item.m.toLowerCase().includes(q);
            }
            return true;
        });

        if (sortBy === 'ult. ingreso') {
            // Mas reciente primero (ISO strings son string-comparable desc).
            // Items sin fecha de ingreso van al final.
            r.sort((a, b) => {
                const av = a.n || '';
                const bv = b.n || '';
                if (av === bv) return (a.c || '').localeCompare(b.c || '');
                if (!av) return 1;   // a sin fecha -> al final
                if (!bv) return -1;  // b sin fecha -> al final
                return bv.localeCompare(av);  // desc
            });
        }
        else if (sortBy === 'stock') r.sort((a, b) => b.s - a.s);
        else if (sortBy === 'codigo') r.sort((a, b) => a.c.localeCompare(b.c));
        else if (sortBy === 'marca') r.sort((a, b) => a.m.localeCompare(b.m));

        return r;
    }, [disponibles, query, filtroMarca, filtroTipo, filtroCanal, sortBy]);

    const stockFreshness = useMemo(() => {
        if (!stockUpdatedAt) return null;
        const date = new Date(stockUpdatedAt);
        if (Number.isNaN(date.getTime())) return null;
        const ageMs = Date.now() - date.getTime();
        const ageDays = Math.max(0, Math.floor(ageMs / (24 * 60 * 60 * 1000)));
        return {
            date,
            ageDays,
            stale: ageMs > STOCK_STALE_DAYS * 24 * 60 * 60 * 1000,
        };
    }, [stockUpdatedAt]);

    // Totales carrito
    const carritoItems = Object.entries(carrito).map(([id, qty]) => {
        const item = CATALOGO.find(i => i.id === parseInt(id));
        return { ...item, qty };
    });
    const totalUnidades = carritoItems.reduce((s, i) => s + i.qty, 0);
    const totalItems = carritoItems.length;

    const alertasCount = useMemo(() => {
        if (!CATALOGO.length) return 0;
        const hoy = new Date();
        const ms30 = 30 * 86_400_000;
        const cfgMap = Object.fromEntries(configAlertas.map(c => [c.tipo, c]));
        const sinMov = CATALOGO.filter(it => !it.o || (hoy - new Date(it.o)) > ms30).length;
        const porVenc = CATALOGO.filter(it => {
            if (!it.v) return false;
            const diff = new Date(it.v) - hoy;
            return diff > 0 && diff <= ms30;
        }).length;
        const stBajo = CATALOGO.filter(it => {
            const cfg = cfgMap[it.t];
            return cfg && cfg.stock_minimo > 0 && it.a <= cfg.stock_minimo;
        }).length;
        return sinMov + porVenc + stBajo;
    }, [CATALOGO, configAlertas]);

    // Cambio de deposito desde el slicer del catalogo. Si el carrito tiene items
    // del deposito anterior, pedimos confirmacion antes de vaciarlo: no se pueden
    // mezclar items de depositos distintos en un mismo pedido.
    const cambiarDeposito = (nuevoId) => {
        const numId = Number(nuevoId);
        if (!numId || numId === Number(depositoSeleccionado)) return;
        if (Object.keys(carrito).length > 0) {
            const ok = window.confirm(
                'Tu carrito tiene items del depósito actual. Si cambiás de depósito, el carrito se vaciará. ¿Continuar?'
            );
            if (!ok) return;
            setCarrito({});
        }
        setDepositoSeleccionado(numId);
    };

    // Handlers carrito
    const addToCart = (id, qty = 1) => {
        const item = CATALOGO.find(i => i.id === id);
        const current = carrito[id] || 0;
        const max = item.a;
        setCarrito({ ...carrito, [id]: Math.min(current + qty, max) });
    };
    const removeFromCart = (id) => {
        const { [id]: _, ...rest } = carrito;
        setCarrito(rest);
    };
    const updateQty = (id, qty) => {
        if (qty <= 0) removeFromCart(id);
        else {
            const item = CATALOGO.find(i => i.id === id);
            setCarrito({ ...carrito, [id]: Math.min(qty, item.a) });
        }
    };

    const enviarPedido = async () => {
        setEnviandoPedido(true);
        setErrorPedido(null);
        try {
            const payload = {
                cliente: cliente.trim(),
                notas: notas,
                direccion: direccion.trim(),
                contacto_nombre: contactoNombre.trim(),
                contacto_tel: contactoTel.trim(),
                // Serializar en orden de semana para que siempre quede "Lunes, Miércoles, Viernes"
                // y no en orden de click del usuario.
                dias_entrega: DIAS_SEMANA
                    .filter(d => diasEntrega.includes(d.key))
                    .map(d => d.key)
                    .join(', '),
                franja_desde: franjaDesde,
                franja_hasta: franjaHasta,
                deposito_id: Number(depositoSeleccionado) || 1,
                // Solicitante: datos de la sesion (el backend valida contra whitelist).
                solicitante_mail: usuario?.mail || '',
                solicitante_nombre: usuario?.nombre || '',
                solicitante_tel: usuario?.telefono || '',
                // Si esta sesion fue abierta como edicion, mandamos el numero del
                // pedido original -> backend dispara el flujo [E] + marca original como editado.
                editado_de: editadoDe,
                items: carritoItems
                    .filter(it => it && it.c)
                    .map(it => ({
                        c: it.c,
                        d: it.d || '',
                        m: it.m || '',
                        t: it.t || '',
                        e: it.e || 'jpg',
                        qty: it.qty,
                    })),
            };
            // apiCall mete Authorization: Bearer <jwt> automaticamente
            await apiCall('/api/pedido', { method: 'POST', body: payload });
            setPedidoEnviado(true);
            setTimeout(() => {
                setCarrito({});
                setShowCart(false);
                setPedidoEnviado(false);
                setCliente('');
                setNotas('');
                setDireccion('');
                setContactoNombre('');
                setContactoTel('');
                setDiasEntrega([]);
                setFranjaDesde('');
                setFranjaHasta('');
                setEditadoDe('');
                setEditError('');
                // El deposito seleccionado se mantiene: el usuario sigue navegando
                // el mismo catalogo despues de enviar el pedido.
            }, 2500);
        } catch (e) {
            console.error('Error enviando pedido:', e);
            setErrorPedido(e.message || 'No se pudo enviar el pedido.');
        } finally {
            setEnviandoPedido(false);
        }
    };

    // Sesion establecida desde AuthScreen (tras login o verify-otp exitoso).
    const handleAuthOk = ({ token, user }) => {
        localStorage.setItem(JWT_KEY, token);
        localStorage.setItem(USER_KEY, JSON.stringify(user));
        setUsuario(user);
    };

    const handleLogout = () => {
        localStorage.removeItem(JWT_KEY);
        localStorage.removeItem(USER_KEY);
        setUsuario(null);
        setCarrito({});
        setShowCart(false);
        setCliente(''); setNotas(''); setDireccion('');
        setContactoNombre(''); setContactoTel('');
        setDiasEntrega([]); setFranjaDesde(''); setFranjaHasta('');
        setEditadoDe('');
        setEditError('');
        setDepositos([]);
        setDepositoSeleccionado(0);
    };

    // Mientras se valida el JWT existente contra el backend, pantalla de "cargando"
    // para evitar flash de login cuando el usuario ya tenia sesion valida.
    if (authBooting || (usuario && cargando)) {
        return (
            <div className="catalogo-filters" style={{
                minHeight: '100vh', backgroundColor: '#F8F6F0',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontFamily: '"JetBrains Mono", monospace', color: '#6B6B7E', fontSize: 12, letterSpacing: '0.2em',
            }}>
                CARGANDO…
            </div>
        );
    }

    // Early return: si no hay sesion, mostrar la pantalla de auth (login/register/etc).
    if (!usuario) {
        return <AuthScreen onAuthOk={handleAuthOk} adminContacto={usuariosData.admin_mail_contacto} />;
    }

    return (
        <div style={{
            fontFamily: '"Space Grotesk", -apple-system, system-ui, sans-serif',
            minHeight: '100vh',
            backgroundColor: '#F8F6F0',
            color: '#1A1A40',
        }}>
            <link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet" />
            <style>{`
                @media (max-width: 760px) {
                    .catalogo-header {
                        padding: 16px 24px !important;
                        position: static !important;
                    }
                    .catalogo-header-inner {
                        align-items: flex-start !important;
                        flex-direction: column !important;
                        gap: 14px !important;
                    }
                    .catalogo-brand {
                        align-items: flex-start !important;
                        gap: 14px !important;
                        width: 100% !important;
                    }
                    .catalogo-brand-title {
                        font-size: 26px !important;
                        line-height: 0.98 !important;
                    }
                    .catalogo-header-actions {
                        align-items: stretch !important;
                        display: grid !important;
                        grid-template-columns: 1fr 1fr !important;
                        width: 100% !important;
                    }
                    .catalogo-user-box {
                        grid-column: 1 / -1 !important;
                        justify-content: space-between !important;
                    }
                    .catalogo-action-button {
                        justify-content: center !important;
                        min-width: 0 !important;
                        padding-left: 12px !important;
                        padding-right: 12px !important;
                    }
                    .catalogo-filters {
                        display: grid !important;
                        grid-template-columns: 1fr !important;
                        padding: 24px 32px 12px !important;
                    }
                    .catalogo-filters > * {
                        width: 100% !important;
                        box-sizing: border-box !important;
                    }
                    .catalogo-filters select,
                    .catalogo-filters button {
                        width: 100% !important;
                    }
                    .catalogo-grid {
                        grid-template-columns: minmax(0, 1fr) !important;
                    }
                    .admin-sidebar {
                        max-width: none !important;
                        border-left: none !important;
                    }
                    .admin-panel-header {
                        flex-direction: column !important;
                        align-items: stretch !important;
                    }
                    .admin-panel-actions {
                        display: grid !important;
                        grid-template-columns: 1fr 1fr 1fr auto !important;
                    }
                    .admin-panel-actions button {
                        justify-content: center !important;
                    }
                    .admin-panel-actions button:last-child {
                        justify-self: end !important;
                    }
                    .admin-stock-filters {
                        grid-template-columns: 1fr !important;
                    }
                    .admin-tabs {
                        overflow-x: auto !important;
                    }
                    .admin-stock-body {
                        display: block !important;
                        overflow: auto !important;
                    }
                    .admin-table-scroll {
                        min-width: 900px !important;
                    }
                }
            `}</style>

            {/* HEADER */}
            <header className="catalogo-header" style={{
                borderBottom: '3px solid #2E2E7F',
                padding: '20px 32px',
                backgroundColor: '#FAFAF7',
                position: 'sticky',
                top: 0,
                zIndex: 50,
                backdropFilter: 'blur(8px)',
            }}>
                <div className="catalogo-header-inner" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', maxWidth: 1400, margin: '0 auto' }}>
                    <div className="catalogo-brand" style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
                        <img
                            src="/LOGO_DREAMCO.png"
                            alt="Dreamco"
                            width={56}
                            height={56}
                            style={{ display: 'block', objectFit: 'contain' }}
                        />
                        <div>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, letterSpacing: '0.2em', color: '#E85050', marginBottom: 4, fontWeight: 600 }}>
                                TRADE MARKETING
                            </div>
                            <h1 className="catalogo-brand-title" style={{ fontSize: 28, fontWeight: 700, letterSpacing: '-0.02em', margin: 0, lineHeight: 1, color: '#2E2E7F' }}>
                                Catálogo Materiales
                            </h1>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#888', marginTop: 6 }}>
                                {filtered.length} / {disponibles.length} items · stock PEDEVE · {new Date().toLocaleDateString('es-AR')}
                                {ocultosSinStock > 0 && (
                                    <span style={{ marginLeft: 6, color: '#AAA' }}>
                                        · {ocultosSinStock} sin disponibilidad
                                    </span>
                                )}
                                {!usuario.admin && usuario.canales?.length > 0 && (
                                    <span style={{ marginLeft: 6, color: '#2E2E7F' }}>
                                        · canales: {usuario.canales.join(', ')}
                                    </span>
                                )}
                            </div>
                        </div>
                    </div>

                    <div className="catalogo-header-actions" style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                        <div className="catalogo-user-box" style={{
                            display: 'flex', alignItems: 'center', gap: 10,
                            padding: '8px 14px', border: '1.5px solid #E0DED8',
                            backgroundColor: '#FAFAF7',
                        }}>
                            <User size={14} strokeWidth={2} color="#2E2E7F" />
                            <div style={{ display: 'flex', flexDirection: 'column', lineHeight: 1.2 }}>
                                <span style={{ fontSize: 12, fontWeight: 600, color: '#1A1A40' }}>
                                    {usuario.nombre}
                                    {usuario.admin && (
                                        <span style={{ marginLeft: 6, fontSize: 9, backgroundColor: '#E85050', color: '#FFF', padding: '1px 6px', borderRadius: 2, letterSpacing: '0.1em', fontFamily: '"JetBrains Mono", monospace' }}>ADMIN</span>
                                    )}
                                </span>
                                <span style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#888' }}>
                                    {usuario.mail}
                                </span>
                            </div>
                            <button
                                onClick={handleLogout}
                                title="Cerrar sesión"
                                style={{
                                    background: 'transparent', border: 'none', cursor: 'pointer',
                                    padding: 4, display: 'flex', alignItems: 'center',
                                }}
                            >
                                <LogOut size={14} strokeWidth={2} color="#888" />
                            </button>
                        </div>

                        {novedades && totalNovedades > 0 && (
                            <button
                                onClick={() => setShowNovedades(true)}
                                title={`${novedades.totales?.altas || 0} altas · ${novedades.totales?.bajas || 0} bajas · ${novedades.totales?.cambios_stock || 0} cambios de stock`}
                                className="catalogo-action-button"
                                style={{
                                    backgroundColor: '#2E2E7F',
                                    color: '#FFFFFF',
                                    border: '2px solid #2E2E7F',
                                    padding: '12px 20px',
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontSize: 13,
                                    fontWeight: 500,
                                    cursor: 'pointer',
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: 10,
                                    transition: 'all 0.2s',
                                    letterSpacing: '0.05em',
                                }}
                            >
                                <TrendingUp size={16} strokeWidth={2.5} />
                                <span>NOVEDADES</span>
                                <span style={{
                                    backgroundColor: '#FFFFFF',
                                    color: '#2E2E7F',
                                    padding: '2px 8px',
                                    borderRadius: 4,
                                    fontWeight: 700,
                                    minWidth: 24,
                                    textAlign: 'center',
                                }}>
                                    {totalNovedades}
                                </span>
                            </button>
                        )}

                        {usuario.admin && (
                            <button
                                onClick={() => setShowAdminStock(true)}
                                title="Panel admin de stock"
                                className="catalogo-action-button"
                                style={{
                                    backgroundColor: '#FFFFFF',
                                    color: '#2E2E7F',
                                    border: '2px solid #2E2E7F',
                                    padding: '12px 16px',
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontSize: 13,
                                    fontWeight: 600,
                                    cursor: 'pointer',
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: 8,
                                    letterSpacing: '0.05em',
                                }}
                            >
                                <Layers size={16} strokeWidth={2.5} />
                                <span>STOCK</span>
                            </button>
                        )}
                        {(usuario.admin || (usuario.depositos_operador?.length || 0) > 0) && (
                            <>
                                <button
                                    onClick={() => setShowAdminPedidos(true)}
                                    title={usuario.admin ? 'Historial de solicitudes' : 'Solicitudes a despachar de tus depósitos'}
                                    className="catalogo-action-button"
                                    style={{
                                        backgroundColor: '#FFFFFF',
                                        color: '#2E2E7F',
                                        border: '2px solid #2E2E7F',
                                        padding: '12px 16px',
                                        fontFamily: '"JetBrains Mono", monospace',
                                        fontSize: 13,
                                        fontWeight: 600,
                                        cursor: 'pointer',
                                        display: 'flex',
                                        alignItems: 'center',
                                        gap: 8,
                                        letterSpacing: '0.05em',
                                    }}
                                >
                                    <ClipboardList size={16} strokeWidth={2.5} />
                                    <span>HISTORIAL</span>
                                </button>
                                {usuario.admin && (
                                    <button
                                        onClick={() => setShowAdminWhitelist(true)}
                                        title="Gestionar whitelist de usuarios"
                                        className="catalogo-action-button"
                                        style={{
                                            backgroundColor: '#FFFFFF',
                                            color: '#2E2E7F',
                                            border: '2px solid #2E2E7F',
                                            padding: '12px 16px',
                                            fontFamily: '"JetBrains Mono", monospace',
                                            fontSize: 13,
                                            fontWeight: 600,
                                            cursor: 'pointer',
                                            display: 'flex',
                                            alignItems: 'center',
                                            gap: 8,
                                            letterSpacing: '0.05em',
                                        }}
                                    >
                                        <Users size={16} strokeWidth={2.5} />
                                        <span>WHITELIST</span>
                                    </button>
                                )}
                                {usuario.admin && (
                                    <button
                                        onClick={() => setShowAlertas(true)}
                                        title="Alertas de stock"
                                        className="catalogo-action-button"
                                        style={{
                                            backgroundColor: alertasCount > 0 ? '#E85050' : '#FFFFFF',
                                            color: alertasCount > 0 ? '#FFFFFF' : '#E85050',
                                            border: '2px solid #E85050',
                                            padding: '12px 16px',
                                            fontFamily: '"JetBrains Mono", monospace',
                                            fontSize: 13,
                                            fontWeight: 600,
                                            cursor: 'pointer',
                                            display: 'flex',
                                            alignItems: 'center',
                                            gap: 8,
                                            letterSpacing: '0.05em',
                                        }}
                                    >
                                        <AlertTriangle size={16} strokeWidth={2.5} />
                                        <span>ALERTAS</span>
                                        {alertasCount > 0 && (
                                            <span style={{
                                                backgroundColor: alertasCount > 0 ? '#FFFFFF' : '#E85050',
                                                color: alertasCount > 0 ? '#E85050' : '#FFFFFF',
                                                borderRadius: '50%',
                                                width: 18, height: 18,
                                                display: 'flex', alignItems: 'center', justifyContent: 'center',
                                                fontSize: 10, fontWeight: 700, lineHeight: 1,
                                            }}>{alertasCount}</span>
                                        )}
                                    </button>
                                )}
                            </>
                        )}

                        <button
                            onClick={() => setShowCart(true)}
                            className="catalogo-action-button"
                            style={{
                                backgroundColor: totalItems > 0 ? '#E85050' : 'transparent',
                                color: totalItems > 0 ? '#FFFFFF' : '#2E2E7F',
                                border: '2px solid #2E2E7F',
                                padding: '12px 20px',
                                fontFamily: '"JetBrains Mono", monospace',
                                fontSize: 13,
                                fontWeight: 500,
                                cursor: 'pointer',
                                display: 'flex',
                                alignItems: 'center',
                                gap: 10,
                                transition: 'all 0.2s',
                                letterSpacing: '0.05em',
                            }}
                        >
                            <ShoppingCart size={16} strokeWidth={2.5} />
                            <span>PEDIDO</span>
                            <span style={{
                                backgroundColor: totalItems > 0 ? '#FFFFFF' : '#2E2E7F',
                                color: totalItems > 0 ? '#E85050' : '#FFFFFF',
                                padding: '2px 8px',
                                borderRadius: 4,
                                fontWeight: 700,
                                minWidth: 24,
                                textAlign: 'center',
                            }}>
                                {totalItems}
                            </span>
                        </button>
                    </div>
                </div>
            </header>

            {(editadoDe || editError) && (
                <div style={{
                    maxWidth: 1400,
                    margin: '18px auto 0',
                    padding: '0 32px',
                }}>
                    <div style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 12,
                        padding: '12px 14px',
                        border: `1.5px solid ${editError ? '#DC2626' : '#2E2E7F'}`,
                        backgroundColor: editError ? '#FEF2F2' : '#EEF2FF',
                        color: editError ? '#991B1B' : '#1A1A40',
                        fontFamily: '"JetBrains Mono", monospace',
                        fontSize: 12,
                        lineHeight: 1.4,
                    }}>
                        <AlertTriangle size={16} strokeWidth={2.5} style={{ flexShrink: 0 }} />
                        <div style={{ flex: 1, minWidth: 0 }}>
                            {editError ? (
                                <span>{editError}</span>
                            ) : (
                                <span>EDITANDO PEDIDO {editadoDe}. Revisar items y datos antes de reenviar.</span>
                            )}
                        </div>
                        {!editError && (
                            <button
                                type="button"
                                onClick={() => setShowCart(true)}
                                style={{
                                    border: '1.5px solid #2E2E7F',
                                    backgroundColor: '#2E2E7F',
                                    color: '#FFFFFF',
                                    padding: '8px 10px',
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontSize: 11,
                                    fontWeight: 700,
                                    cursor: 'pointer',
                                    whiteSpace: 'nowrap',
                                }}
                            >
                                VER PEDIDO
                            </button>
                        )}
                    </div>
                </div>
            )}

            {stockFreshness?.stale && (
                <div style={{
                    maxWidth: 1400,
                    margin: '18px auto 0',
                    padding: '0 32px',
                }}>
                    <div style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 12,
                        padding: '12px 14px',
                        border: '1.5px solid #D97706',
                        backgroundColor: '#FFFBEB',
                        color: '#92400E',
                        fontFamily: '"JetBrains Mono", monospace',
                        fontSize: 12,
                        lineHeight: 1.4,
                    }}>
                        <AlertTriangle size={16} strokeWidth={2.5} style={{ flexShrink: 0 }} />
                        <div style={{ flex: 1, minWidth: 0 }}>
                            STOCK SULG SIN ACTUALIZAR HACE {stockFreshness.ageDays} DIAS.
                            Ultima sync: {stockFreshness.date.toLocaleString('es-AR')}.
                        </div>
                    </div>
                </div>
            )}

            {/* FILTROS */}
            <div className="catalogo-grid" style={{
                maxWidth: 1400,
                margin: '0 auto',
                padding: '24px 32px 16px',
                display: 'flex',
                gap: 12,
                flexWrap: 'wrap',
                alignItems: 'center',
            }}>
                <div style={{
                    flex: '1 1 320px',
                    position: 'relative',
                }}>
                    <Search size={16} style={{ position: 'absolute', left: 14, top: '50%', transform: 'translateY(-50%)', color: '#888', pointerEvents: 'none' }} />
                    <input
                        type="text"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        placeholder="Buscar por código, descripción o marca..."
                        style={{
                            width: '100%',
                            padding: '14px 14px 14px 42px',
                            border: '1.5px solid #2E2E7F',
                            fontSize: 14,
                            fontFamily: 'inherit',
                            backgroundColor: '#FAFAF7',
                            outline: 'none',
                            transition: 'background-color 0.15s',
                            boxSizing: 'border-box',
                        }}
                    />
                </div>

                {depositos.length > 1 && (
                    <div style={{ position: 'relative' }}>
                        <select
                            value={depositoSeleccionado || ''}
                            onChange={(e) => cambiarDeposito(e.target.value)}
                            style={{
                                padding: '14px 36px 14px 14px',
                                border: '1.5px solid #2E2E7F',
                                fontSize: 13,
                                fontFamily: '"JetBrains Mono", monospace',
                                backgroundColor: '#FAFAF7',
                                outline: 'none',
                                appearance: 'none',
                                cursor: 'pointer',
                                fontWeight: 700,
                                letterSpacing: '0.04em',
                                color: '#2E2E7F',
                            }}
                        >
                            {depositos.map(d => (
                                <option key={d.id} value={d.id}>{(d.nombre || '').toUpperCase()}</option>
                            ))}
                        </select>
                        <span style={{
                            position: 'absolute',
                            right: 14,
                            top: '50%',
                            transform: 'translateY(-50%)',
                            pointerEvents: 'none',
                            fontSize: 10,
                            color: '#2E2E7F',
                        }}>▼</span>
                    </div>
                )}
                <Select label="Marca" value={filtroMarca} onChange={setFiltroMarca} options={marcas} />
                <Select label="Tipo" value={filtroTipo} onChange={setFiltroTipo} options={tipos} />
                <Select label="Canal" value={filtroCanal} onChange={setFiltroCanal} options={canales} />
                <Select label="Ordenar" value={sortBy} onChange={setSortBy} options={['ult. ingreso', 'stock', 'codigo', 'marca']} />

                {(filtroMarca !== 'Todas' || filtroTipo !== 'Todos' || filtroCanal !== 'Todos' || query) && (
                    <button
                        onClick={() => { setFiltroMarca('Todas'); setFiltroTipo('Todos'); setFiltroCanal('Todos'); setQuery(''); }}
                        style={{
                            padding: '14px 18px',
                            border: '1.5px solid #2E2E7F',
                            backgroundColor: '#2E2E7F',
                            color: '#FAFAF7',
                            fontFamily: '"JetBrains Mono", monospace',
                            fontSize: 12,
                            fontWeight: 500,
                            cursor: 'pointer',
                            letterSpacing: '0.05em',
                        }}
                    >
                        × LIMPIAR
                    </button>
                )}
            </div>

            {/* CHIPS DE FILTROS ACTIVOS */}
            {(filtroMarca !== 'Todas' || filtroTipo !== 'Todos' || filtroCanal !== 'Todos') && (
                <div style={{ maxWidth: 1400, margin: '0 auto', padding: '0 32px 8px', display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {filtroMarca !== 'Todas' && <Chip label={`Marca: ${filtroMarca}`} color={MARCA_COLORS[filtroMarca]?.bg} />}
                    {filtroTipo !== 'Todos' && <Chip label={`Tipo: ${filtroTipo}`} color={TIPO_LABELS[filtroTipo]?.color} />}
                    {filtroCanal !== 'Todos' && <Chip label={`Canal: ${filtroCanal}`} color="#2E2E7F" />}
                </div>
            )}

            {/* GRID DE MATERIALES */}
            <div style={{
                maxWidth: 1400,
                margin: '0 auto',
                padding: '16px 32px 80px',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))',
                gap: 20,
            }}>
                {filtered.length === 0 ? (
                    <div style={{ gridColumn: '1 / -1', textAlign: 'center', padding: 80, color: '#888' }}>
                        <Package size={48} style={{ margin: '0 auto 16px', opacity: 0.3 }} />
                        <p style={{ fontSize: 14 }}>No hay materiales que coincidan con los filtros</p>
                    </div>
                ) : filtered.map(item => (
                    <MaterialCard
                        key={item.id}
                        item={item}
                        carritoQty={carrito[item.id] || 0}
                        onClick={() => setSelectedItem(item)}
                        onAdd={() => addToCart(item.id)}
                    />
                ))}
            </div>

            {/* MODAL DETALLE */}
            {selectedItem && (
                <DetalleModal
                    item={selectedItem}
                    qty={carrito[selectedItem.id] || 0}
                    onClose={() => setSelectedItem(null)}
                    onAdd={(q) => { addToCart(selectedItem.id, q); setSelectedItem(null); }}
                />
            )}

            {/* CARRITO SLIDE-OUT */}
            {showCart && (
                <CarritoSidebar
                    items={carritoItems}
                    totalUnidades={totalUnidades}
                    cliente={cliente} setCliente={setCliente}
                    notas={notas} setNotas={setNotas}
                    direccion={direccion} setDireccion={setDireccion}
                    contactoNombre={contactoNombre} setContactoNombre={setContactoNombre}
                    contactoTel={contactoTel} setContactoTel={setContactoTel}
                    diasEntrega={diasEntrega} setDiasEntrega={setDiasEntrega}
                    franjaDesde={franjaDesde} setFranjaDesde={setFranjaDesde}
                    franjaHasta={franjaHasta} setFranjaHasta={setFranjaHasta}
                    depositoNombre={depositos.find(d => d.id === Number(depositoSeleccionado))?.nombre || ''}
                    editadoDe={editadoDe}
                    pedidoEnviado={pedidoEnviado}
                    enviando={enviandoPedido}
                    error={errorPedido}
                    onClose={() => { if (!enviandoPedido) setShowCart(false); }}
                    onUpdateQty={updateQty}
                    onRemove={removeFromCart}
                    onEnviar={enviarPedido}
                />
            )}

            {/* NOVEDADES SLIDE-OUT */}
            {showNovedades && novedades && (
                <NovedadesSidebar
                    novedades={novedades}
                    onClose={() => setShowNovedades(false)}
                />
            )}

            {showAdminPedidos && (usuario.admin || (usuario.depositos_operador?.length || 0) > 0) && (
                <AdminPedidosSidebar usuario={usuario} onClose={() => setShowAdminPedidos(false)} />
            )}

            {showAdminStock && usuario.admin && (
                <AdminStockSidebar onClose={() => setShowAdminStock(false)} />
            )}

            {showAdminWhitelist && usuario.admin && (
                <AdminWhitelistSidebar onClose={() => setShowAdminWhitelist(false)} />
            )}

            {showAlertas && usuario.admin && (
                <AlertasSidebar
                    catalogo={CATALOGO}
                    configAlertas={configAlertas}
                    onConfigChange={setConfigAlertas}
                    onClose={() => setShowAlertas(false)}
                />
            )}

            {/* FOOTER */}
            <AppFooter
                usuario={usuario}
                adminContacto={usuariosData.admin_mail_contacto}
                tieneNovedades={!!novedades && totalNovedades > 0}
                onOpenCarrito={() => setShowCart(true)}
                onOpenNovedades={() => setShowNovedades(true)}
                onOpenPedidos={() => setShowAdminPedidos(true)}
                onOpenStock={() => setShowAdminStock(true)}
                onOpenPolicy={() => setShowPolicy(true)}
                onOpenManual={() => setShowManual(true)}
                onLogout={handleLogout}
            />

            {/* MODAL POLÍTICAS */}
            {showPolicy && <PolicyModal onClose={() => setShowPolicy(false)} />}

            {/* MODAL MANUAL DE USUARIO */}
            {showManual && <ManualModal onClose={() => setShowManual(false)} />}
        </div>
    );
}

// ========================== COMPONENTES ==========================

// Placeholder visual cuando no hay foto: usa colores de marca + codigo
function MaterialPlaceholder({ alt }) {
    const text = alt || '';
    const upper = text.toUpperCase();

    // Extraer codigo del producto del alt (formato: "MARCA CODIGO DESCRIPCION")
    const parts = text.trim().split(' ').filter(Boolean);
    let marca = parts[0] || '';
    let codigo = parts[1] || '';

    // Detectar marca y asignar colores
    let bg = '#F3EEE0';
    let fg = '#2E2E7F';

    if (upper.includes('ARIEL')) { bg = '#E8EDF7'; fg = '#0A1F4D'; }
    else if (upper.includes('PLUSBELLE')) { bg = '#FCE4EC'; fg = '#AD1457'; }
    else if (upper.includes('ZORRO')) { bg = '#FFF3E0'; fg = '#E65100'; }
    else if (upper.includes('MAGISTRAL')) { bg = '#E8F5E9'; fg = '#1B5E20'; }
    else if (upper.includes('ACE')) { bg = '#FFEBEE'; fg = '#B71C1C'; }
    else if (upper.includes('OKEBON')) { bg = '#F3E5F5'; fg = '#4A148C'; }
    else if (upper.includes('DREAMCO') || upper.includes('DRE')) { bg = '#F3EEE0'; fg = '#2E2E7F'; }

    const patternId = `p-${useId().replace(/:/g, '')}`;

    return (
        <div style={{
            width: '100%',
            aspectRatio: '1',
            backgroundColor: bg,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            position: 'relative',
            overflow: 'hidden',
        }}>
            {/* Pattern geometrico de fondo */}
            <svg width="100%" height="100%" style={{ position: 'absolute', inset: 0, opacity: 0.06 }}>
                <defs>
                    <pattern id={patternId} x="0" y="0" width="24" height="24" patternUnits="userSpaceOnUse">
                        <path d="M 12 0 L 24 12 L 12 24 L 0 12 Z" stroke={fg} strokeWidth="0.5" fill="none" />
                    </pattern>
                </defs>
                <rect width="100%" height="100%" fill={`url(#${patternId})`} />
            </svg>

            {/* Codigo grande */}
            <div style={{
                fontFamily: '"Space Grotesk", sans-serif',
                fontSize: '22%',
                fontWeight: 700,
                color: fg,
                lineHeight: 1,
                letterSpacing: '-0.04em',
                zIndex: 2,
                textAlign: 'center',
                padding: '0 16px',
                wordBreak: 'break-all',
            }}>
                {codigo || marca}
            </div>

            {/* Icono camara = sin foto */}
            <div style={{
                marginTop: '6%',
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                opacity: 0.4,
                zIndex: 2,
            }}>
                <ImageIcon size={14} strokeWidth={1.5} color={fg} />
                <span style={{
                    fontSize: '7%',
                    fontFamily: '"JetBrains Mono", monospace',
                    color: fg,
                    letterSpacing: '0.1em',
                    fontWeight: 500,
                }}>
                    IMG SYNC PEND
                </span>
            </div>
        </div>
    );
}

function Select({ value, onChange, options }) {
    return (
        <div style={{ position: 'relative' }}>
            <select
                value={value}
                onChange={(e) => onChange(e.target.value)}
                style={{
                    padding: '14px 36px 14px 14px',
                    border: '1.5px solid #2E2E7F',
                    fontSize: 13,
                    fontFamily: '"JetBrains Mono", monospace',
                    backgroundColor: '#FAFAF7',
                    outline: 'none',
                    appearance: 'none',
                    cursor: 'pointer',
                    fontWeight: 500,
                    letterSpacing: '0.02em',
                }}
            >
                {options.map(o => <option key={o} value={o}>{typeof o === 'string' ? o.toUpperCase() : o}</option>)}
            </select>
            <span style={{
                position: 'absolute',
                right: 14,
                top: '50%',
                transform: 'translateY(-50%)',
                pointerEvents: 'none',
                fontSize: 10,
                color: '#666',
            }}>▼</span>
        </div>
    );
}

function Chip({ label, color }) {
    return (
        <div style={{
            display: 'inline-flex',
            alignItems: 'center',
            padding: '6px 12px',
            backgroundColor: color || '#111',
            color: '#FAFAF7',
            fontSize: 11,
            fontFamily: '"JetBrains Mono", monospace',
            fontWeight: 500,
            letterSpacing: '0.05em',
            borderRadius: 2,
        }}>
            {label.toUpperCase()}
        </div>
    );
}

function ItemImage({ alt, size = 'card', item = null }) {
    const [error, setError] = useState(false);
    const [loading, setLoading] = useState(true);

    // Las fotos las baja sulg_sync.py (que sí puede autenticar contra SULG)
    // y las copia a catalogo/public/fotos/{codigo}.{ext} — Vite las sirve como estáticas.
    // La extensión viene en item.e (jpg/png/etc.), derivada del foto_url original.
    const codigo = item?.c;
    const ext = item?.e || 'jpg';
    const proxiedUrl = codigo && ext
        ? `${SUPABASE_FOTOS_BASE}/${codigo}.${ext}`
        : null;

    if (error || !proxiedUrl) {
        return (
            <MaterialPlaceholder alt={alt} size={size} />
        );
    }

    return (
        <div style={{
            width: '100%',
            aspectRatio: '1',
            backgroundColor: '#EFEEE9',
            position: 'relative',
            overflow: 'hidden',
        }}>
            {loading && (
                <div style={{
                    position: 'absolute',
                    inset: 0,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#B8B6AE',
                }}>
                    <div style={{
                        width: 24,
                        height: 24,
                        border: '2px solid #E0DED8',
                        borderTopColor: '#888',
                        borderRadius: '50%',
                        animation: 'spin 0.8s linear infinite',
                    }} />
                </div>
            )}
            <img
                src={proxiedUrl}
                alt={alt}
                onLoad={() => setLoading(false)}
                onError={() => { setError(true); setLoading(false); }}
                style={{
                    width: '100%',
                    height: '100%',
                    objectFit: 'contain',
                    display: 'block',
                    padding: 8,
                    boxSizing: 'border-box',
                    opacity: loading ? 0 : 1,
                    transition: 'opacity 0.3s',
                }}
            />
            <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
        </div>
    );
}

function MaterialCard({ item, carritoQty, onClick, onAdd }) {
    const marcaColor = MARCA_COLORS[item.m] || MARCA_COLORS['Sin marca'];
    const tipoInfo = TIPO_LABELS[item.t] || TIPO_LABELS['Sin tipo'];
    const lowStock = item.a < 20;

    return (
        <div
            onClick={onClick}
            style={{
                border: '1.5px solid #2E2E7F',
                backgroundColor: '#FFFFFF',
                cursor: 'pointer',
                transition: 'all 0.2s ease',
                position: 'relative',
                display: 'flex',
                flexDirection: 'column',
            }}
            onMouseEnter={(e) => { e.currentTarget.style.transform = 'translate(-2px, -2px)'; e.currentTarget.style.boxShadow = '4px 4px 0 #2E2E7F'; }}
            onMouseLeave={(e) => { e.currentTarget.style.transform = 'translate(0,0)'; e.currentTarget.style.boxShadow = 'none'; }}
        >
            {/* Header marca */}
            <div style={{
                padding: '8px 12px',
                backgroundColor: marcaColor.bg,
                color: marcaColor.fg,
                fontFamily: '"JetBrains Mono", monospace',
                fontSize: 10,
                fontWeight: 700,
                letterSpacing: '0.1em',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
            }}>
                <span>{item.m}</span>
                <span style={{
                    backgroundColor: 'rgba(255,255,255,0.2)',
                    padding: '2px 6px',
                    fontSize: 9,
                    borderRadius: 2,
                }}>
                    {tipoInfo.label}
                </span>
            </div>

            {/* Imagen */}
            <ItemImage url={item.f} alt={(item.m || "") + " " + item.c + " " + item.d} item={item} />

            {/* Info */}
            <div style={{ padding: 14, flex: 1, display: 'flex', flexDirection: 'column' }}>
                <div style={{
                    fontFamily: '"JetBrains Mono", monospace',
                    fontSize: 10,
                    color: '#666',
                    marginBottom: 4,
                    letterSpacing: '0.05em',
                }}>
                    {item.c}
                </div>
                <div style={{
                    fontSize: 13,
                    fontWeight: 500,
                    lineHeight: 1.3,
                    marginBottom: 12,
                    color: '#111',
                    minHeight: 34,
                    display: '-webkit-box',
                    WebkitLineClamp: 2,
                    WebkitBoxOrient: 'vertical',
                    overflow: 'hidden',
                }}>
                    {item.d}
                </div>

                {/* Stock bar */}
                <div style={{ marginTop: 'auto' }}>
                    <div style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'baseline',
                        marginBottom: 4,
                    }}>
                        <span style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#666', letterSpacing: '0.05em' }}>DISPONIBLE</span>
                        <span style={{
                            fontFamily: '"JetBrains Mono", monospace',
                            fontSize: 16,
                            fontWeight: 700,
                            color: lowStock ? '#DC2626' : '#111',
                        }}>
                            {item.a.toLocaleString('es-AR')}
                        </span>
                    </div>
                    {lowStock && (
                        <div style={{
                            fontSize: 10,
                            color: '#DC2626',
                            fontFamily: '"JetBrains Mono", monospace',
                            letterSpacing: '0.05em',
                            marginBottom: 8,
                        }}>
                            ⚠ STOCK BAJO
                        </div>
                    )}

                    <button
                        onClick={(e) => { e.stopPropagation(); onAdd(); }}
                        disabled={item.a === 0 || carritoQty >= item.a}
                        style={{
                            width: '100%',
                            padding: '10px',
                            border: '1.5px solid #111',
                            backgroundColor: carritoQty > 0 ? '#E85050' : '#F8F6F0',
                            color: carritoQty > 0 ? '#FFFFFF' : '#2E2E7F',
                            fontFamily: '"JetBrains Mono", monospace',
                            fontSize: 11,
                            fontWeight: 600,
                            cursor: item.a === 0 || carritoQty >= item.a ? 'not-allowed' : 'pointer',
                            opacity: item.a === 0 || carritoQty >= item.a ? 0.3 : 1,
                            letterSpacing: '0.08em',
                            transition: 'all 0.15s',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: 6,
                        }}
                    >
                        {carritoQty > 0 ? (
                            <>
                                <Check size={12} strokeWidth={3} />
                                <span>EN PEDIDO ({carritoQty})</span>
                            </>
                        ) : (
                            <>
                                <Plus size={12} strokeWidth={3} />
                                <span>AGREGAR</span>
                            </>
                        )}
                    </button>
                </div>
            </div>
        </div>
    );
}

function DetalleModal({ item, qty: initQty, onClose, onAdd }) {
    const [qty, setQty] = useState(initQty > 0 ? initQty : 1);
    const marcaColor = MARCA_COLORS[item.m] || MARCA_COLORS['Sin marca'];

    return (
        <div
            onClick={onClose}
            style={{
                position: 'fixed',
                inset: 0,
                backgroundColor: 'rgba(46,46,127,0.75)',
                zIndex: 100,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                padding: 20,
                backdropFilter: 'blur(4px)',
            }}
        >
            <div
                onClick={(e) => e.stopPropagation()}
                className="admin-sidebar"
                style={{
                    backgroundColor: '#FAFAF7',
                    maxWidth: 900,
                    width: '100%',
                    maxHeight: '90vh',
                    overflow: 'auto',
                    border: '2px solid #2E2E7F',
                    position: 'relative',
                    display: 'grid',
                    gridTemplateColumns: '1fr 1fr',
                }}
            >
                <button
                    onClick={onClose}
                    style={{
                        position: 'absolute',
                        top: 12,
                        right: 12,
                        background: '#2E2E7F',
                        color: '#FFFFFF',
                        border: 'none',
                        width: 36,
                        height: 36,
                        cursor: 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        zIndex: 10,
                    }}
                >
                    <X size={18} strokeWidth={2.5} />
                </button>

                <div style={{ borderRight: '1.5px solid #111' }}>
                    <ItemImage url={item.f} alt={(item.m || "") + " " + item.c + " " + item.d} size="modal" item={item} />
                </div>

                <div style={{ padding: 28, display: 'flex', flexDirection: 'column' }}>
                    <div style={{
                        display: 'inline-block',
                        padding: '4px 10px',
                        backgroundColor: marcaColor.bg,
                        color: marcaColor.fg,
                        fontFamily: '"JetBrains Mono", monospace',
                        fontSize: 10,
                        fontWeight: 700,
                        letterSpacing: '0.12em',
                        marginBottom: 16,
                        width: 'fit-content',
                    }}>
                        {item.m}
                    </div>

                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#666', marginBottom: 8, letterSpacing: '0.05em' }}>
                        CÓDIGO: {item.c}
                    </div>

                    <h2 style={{ fontSize: 22, fontWeight: 700, lineHeight: 1.2, margin: '0 0 20px', letterSpacing: '-0.01em' }}>
                        {item.d}
                    </h2>

                    <div style={{
                        display: 'grid',
                        gridTemplateColumns: '1fr 1fr',
                        gap: 12,
                        marginBottom: 20,
                        padding: 16,
                        border: '1px solid #2E2E7F',
                        backgroundColor: '#F3EEE0',
                    }}>
                        <DataCell label="STOCK TOTAL" value={item.s.toLocaleString('es-AR')} />
                        <DataCell label="DISPONIBLE" value={item.a.toLocaleString('es-AR')} highlight />
                        <DataCell label="TIPO" value={item.t} small />
                        <DataCell label="FAMILIA" value={item.r} small />
                        <DataCell label="UNIDAD DE MEDIDA" value={item.u} small />
                        <DataCell label="DIMENSIONES" value={item.x || '—'} small />
                    </div>

                    <div style={{ marginTop: 'auto' }}>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#666', marginBottom: 8, letterSpacing: '0.1em' }}>
                            CANTIDAD A SOLICITAR
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', border: '1.5px solid #2E2E7F', width: 'fit-content', marginBottom: 16 }}>
                            <button
                                onClick={() => setQty(Math.max(1, qty - 1))}
                                style={{ padding: 12, background: '#FFFFFF', border: 'none', borderRight: '1.5px solid #2E2E7F', cursor: 'pointer' }}
                            >
                                <Minus size={14} strokeWidth={2.5} />
                            </button>
                            <input
                                type="number"
                                value={qty}
                                onChange={(e) => setQty(Math.max(1, Math.min(parseInt(e.target.value) || 1, item.a)))}
                                style={{
                                    width: 80,
                                    padding: 12,
                                    textAlign: 'center',
                                    border: 'none',
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontSize: 16,
                                    fontWeight: 600,
                                    backgroundColor: '#FFFFFF',
                                    outline: 'none',
                                }}
                            />
                            <button
                                onClick={() => setQty(Math.min(item.a, qty + 1))}
                                style={{ padding: 12, background: '#FFFFFF', border: 'none', borderLeft: '1.5px solid #2E2E7F', cursor: 'pointer' }}
                            >
                                <Plus size={14} strokeWidth={2.5} />
                            </button>
                        </div>

                        <button
                            onClick={() => onAdd(qty)}
                            disabled={item.a === 0}
                            style={{
                                width: '100%',
                                padding: 16,
                                backgroundColor: '#E85050',
                                color: '#FFFFFF',
                                border: 'none',
                                fontFamily: '"JetBrains Mono", monospace',
                                fontSize: 13,
                                fontWeight: 600,
                                letterSpacing: '0.08em',
                                cursor: item.a === 0 ? 'not-allowed' : 'pointer',
                                opacity: item.a === 0 ? 0.3 : 1,
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                gap: 10,
                            }}
                        >
                            <ShoppingCart size={14} strokeWidth={2.5} />
                            AGREGAR AL PEDIDO
                            <ArrowRight size={14} strokeWidth={2.5} />
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
}

function DataCell({ label, value, highlight, small }) {
    return (
        <div>
            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#666', marginBottom: 4, letterSpacing: '0.1em' }}>
                {label}
            </div>
            <div style={{
                fontFamily: small ? 'inherit' : '"JetBrains Mono", monospace',
                fontSize: small ? 12 : 18,
                fontWeight: small ? 500 : 700,
                color: highlight ? '#E85050' : '#1A1A40',
                lineHeight: 1.2,
            }}>
                {value}
            </div>
        </div>
    );
}

function CarritoSidebar({
    items, totalUnidades,
    cliente, setCliente,
    notas, setNotas,
    direccion, setDireccion,
    contactoNombre, setContactoNombre,
    contactoTel, setContactoTel,
    diasEntrega, setDiasEntrega,
    franjaDesde, setFranjaDesde,
    franjaHasta, setFranjaHasta,
    depositoNombre,
    editadoDe,
    pedidoEnviado, enviando, error,
    onClose, onUpdateQty, onRemove, onEnviar,
}) {
    const inputStyle = {
        width: '100%',
        padding: 10,
        marginTop: 4,
        border: '1.5px solid #2E2E7F',
        fontFamily: 'inherit',
        fontSize: 13,
        boxSizing: 'border-box',
        backgroundColor: '#FFFFFF',
        outline: 'none',
    };
    const selectStyle = { ...inputStyle, appearance: 'auto' };
    const labelStyle = {
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 10,
        color: '#666',
        letterSpacing: '0.1em',
        display: 'block',
    };
    const asterisco = <span style={{ color: '#E85050', marginLeft: 2 }}>*</span>;

    const formValido =
        items.length > 0 &&
        cliente.trim() &&
        direccion.trim() &&
        contactoNombre.trim() &&
        contactoTel.trim() &&
        (Array.isArray(diasEntrega) ? diasEntrega.length > 0 : !!diasEntrega) &&
        franjaDesde &&
        franjaHasta;

    const toggleDia = (dia) => {
        const arr = Array.isArray(diasEntrega) ? diasEntrega : [];
        if (arr.includes(dia)) setDiasEntrega(arr.filter(x => x !== dia));
        else setDiasEntrega([...arr, dia]);
    };

    const puedeEnviar = formValido && !enviando;
    const esEdicion = !!editadoDe;
    return (
        <>
        <style>{`
            .print-portal { display: none; }
            .print-portal, .print-portal * { font-family: 'Aptos Display', 'Aptos', 'Segoe UI Variable Display', 'Segoe UI', Inter, system-ui, -apple-system, sans-serif !important; font-weight: 500; color: #1A1A40; -webkit-font-smoothing: antialiased; }
            .print-portal b, .print-portal strong { font-weight: 800; }
            @media print {
                @page { size: A4; margin: 0; }
                html, body { height: auto !important; overflow: visible !important; background: #fff !important; margin: 0 !important; padding: 0 !important; }
                body > *:not(.print-portal) { display: none !important; }
                .print-portal { display: block !important; background: #fff !important; color: #000 !important; padding: 0 1.2cm !important; box-sizing: border-box !important; }
            }
        `}</style>
        {createPortal(
            <div className="print-portal">
                <table style={{ width: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' }}>
                    <thead style={{ display: 'table-header-group' }}>
                        <tr>
                            <td style={{ padding: '1.2cm 0 12px 0' }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 14, borderBottom: '3px solid #2E2E7F', paddingBottom: 12 }}>
                                    <img src="/LOGO_DREAMCO.png" alt="Dreamco" style={{ width: 44, height: 44, objectFit: 'contain' }} />
                                    <div>
                                        <div style={{ fontSize: 18, fontWeight: 800, color: '#2E2E7F', lineHeight: 1.2 }}>Material Disponible</div>
                                        <div style={{ fontSize: 11, color: '#666', fontFamily: 'monospace', marginTop: 3, letterSpacing: '0.02em' }}>
                                            Sujeto a disponibilidad al momento de ingreso del pedido
                                        </div>
                                        <div style={{ fontSize: 11, color: '#666', fontFamily: 'monospace', marginTop: 2 }}>
                                            Para uso interno · {new Date().toLocaleDateString('es-AR')} · {items.length} items
                                        </div>
                                    </div>
                                </div>
                            </td>
                        </tr>
                    </thead>
                    <tbody>
                    {items.map((item, idx) => {
                        const marcaColor = MARCA_COLORS[item.m] || MARCA_COLORS['Sin marca'];
                        const fotoUrl = `${SUPABASE_FOTOS_BASE}/${item.c}.${(item.e || 'jpg').toLowerCase()}`;
                        return (
                            <tr key={item.id} style={{ pageBreakInside: 'avoid' }}>
                                <td style={{ padding: 0, borderBottom: idx < items.length - 1 ? '1px solid #E0DED8' : 'none' }}>
                                    <div style={{ display: 'flex', gap: 18, padding: '12px 0', alignItems: 'flex-start' }}>
                                        <img src={fotoUrl} alt={item.c} style={{ width: 250, height: 250, objectFit: 'contain', flexShrink: 0, border: '1px solid #E0DED8', background: '#FAFAF7', borderRadius: 4 }} />
                                        <div style={{ flex: 1, minWidth: 0, paddingTop: 4 }}>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                                                <span style={{ background: marcaColor.bg, color: marcaColor.fg, fontSize: 13, fontWeight: 800, padding: '4px 11px', letterSpacing: '0.08em' }}>{item.m || 'SIN MARCA'}</span>
                                                <span style={{ fontSize: 18, fontWeight: 900, color: '#1A1A40', letterSpacing: '0.03em', background: '#F0EFEA', padding: '3px 10px', borderRadius: 3 }}>{item.c}</span>
                                            </div>
                                            <div style={{ fontSize: 18, fontWeight: 800, color: '#1A1A40', marginBottom: 12, lineHeight: 1.3 }}>{item.d}</div>
                                            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '7px 20px', fontSize: 14, color: '#1A1A40', fontWeight: 600 }}>
                                                {item.t && <div><span style={{ color: '#6B6B7E', fontSize: 11, fontWeight: 700, letterSpacing: '0.06em' }}>TIPO </span>{item.t}</div>}
                                                {item.r && item.r !== 'SIN ASIGNAR' && <div><span style={{ color: '#6B6B7E', fontSize: 11, fontWeight: 700, letterSpacing: '0.06em' }}>MARCA </span>{item.r}</div>}
                                                {item.x && <div style={{ gridColumn: '1 / -1' }}><span style={{ color: '#6B6B7E', fontSize: 11, fontWeight: 700, letterSpacing: '0.06em' }}>DIM. </span>{item.x}</div>}
                                                <div style={{ gridColumn: '1 / -1' }}><span style={{ color: '#6B6B7E', fontSize: 11, fontWeight: 700, letterSpacing: '0.06em' }}>DISPONIBLE: </span><b style={{ color: item.a > 0 ? '#059669' : '#E85050', fontWeight: 800 }}>{item.a}</b></div>
                                            </div>
                                        </div>
                                    </div>
                                </td>
                            </tr>
                        );
                    })}
                    </tbody>
                    <tfoot style={{ display: 'table-footer-group' }}>
                        <tr><td style={{ padding: '0 0 1.2cm 0' }}></td></tr>
                    </tfoot>
                </table>
            </div>,
            document.body
        )}
        <div
            className="carrito-print-overlay"
            onClick={onClose}
            style={{
                position: 'fixed',
                inset: 0,
                backgroundColor: 'rgba(46,46,127,0.5)',
                zIndex: 200,
                display: 'flex',
                justifyContent: 'flex-end',
                backdropFilter: 'blur(2px)',
            }}
        >
            <div
                className="carrito-print-target"
                onClick={(e) => e.stopPropagation()}
                style={{
                    width: '100%',
                    maxWidth: 480,
                    backgroundColor: '#FAFAF7',
                    height: '100%',
                    overflow: 'auto',
                    borderLeft: '2px solid #2E2E7F',
                    display: 'flex',
                    flexDirection: 'column',
                }}
            >
                {pedidoEnviado ? (
                    <div style={{ padding: 60, textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20, flex: 1, justifyContent: 'center' }}>
                        <div style={{
                            width: 80, height: 80, borderRadius: '50%', backgroundColor: '#059669',
                            display: 'flex', alignItems: 'center', justifyContent: 'center',
                            animation: 'scaleIn 0.4s ease',
                        }}>
                            <Check size={40} color="#FAFAF7" strokeWidth={3} />
                        </div>
                        <div>
                            <h3 style={{ fontSize: 22, fontWeight: 700, margin: 0, marginBottom: 8 }}>{esEdicion ? 'Pedido editado enviado' : 'Pedido enviado'}</h3>
                            <p style={{ fontSize: 13, color: '#666', fontFamily: '"JetBrains Mono", monospace', letterSpacing: '0.05em' }}>
                                EMAIL → PEDEVE · NOTIFICACIÓN AL APROBADOR
                            </p>
                        </div>
                        <style>{`@keyframes scaleIn { from { transform: scale(0); } to { transform: scale(1); } }`}</style>
                    </div>
                ) : (
                    <>
                        <div style={{
                            padding: '20px 24px',
                            borderBottom: '2px solid #2E2E7F',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                        }}>
                            <div>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#666', letterSpacing: '0.15em' }}>PEDIDO EN PREPARACIÓN</div>
                                <h2 style={{ fontSize: 20, fontWeight: 700, margin: 0 }}>
                                    {items.length} items · {totalUnidades.toLocaleString('es-AR')} un
                                </h2>
                                {esEdicion && (
                                    <div style={{
                                        marginTop: 6,
                                        display: 'inline-flex',
                                        alignItems: 'center',
                                        gap: 6,
                                        padding: '4px 8px',
                                        border: '1px solid #2E2E7F',
                                        backgroundColor: '#EEF2FF',
                                        color: '#2E2E7F',
                                        fontFamily: '"JetBrains Mono", monospace',
                                        fontSize: 10,
                                        fontWeight: 700,
                                        letterSpacing: '0.08em',
                                    }}>
                                        <AlertTriangle size={12} strokeWidth={2.5} />
                                        EDITA {editadoDe}
                                    </div>
                                )}
                            </div>
                            <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                                <button
                                    className="carrito-print-btn"
                                    onClick={() => {
                                        const originalTitle = document.title;
                                        document.title = ' ';
                                        const restore = () => { document.title = originalTitle; window.removeEventListener('afterprint', restore); };
                                        window.addEventListener('afterprint', restore);
                                        setTimeout(() => window.print(), 0);
                                    }}
                                    title="Exportar PDF"
                                    style={{ background: 'transparent', border: '1.5px solid #2E2E7F', cursor: 'pointer', padding: '4px 8px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 5, color: '#2E2E7F', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700, letterSpacing: '0.05em' }}
                                >
                                    <Printer size={13} strokeWidth={2.5} /> PDF
                                </button>
                                <button
                                    onClick={() => {
                                        const fecha = new Date().toISOString().slice(0, 10);
                                        const filas = items.map(it => ({
                                            'Código': it.c,
                                            'Descripción': it.d,
                                            'Marca': it.m || '',
                                            'Tipo': it.t || '',
                                            'Familia': it.r || '',
                                            'Unidad de medida': it.u || '',
                                            'Cantidad': it.qty,
                                        }));
                                        descargarXLSX(filas, `pedido_${fecha}.xlsx`);
                                    }}
                                    title="Exportar Excel"
                                    style={{ background: 'transparent', border: '1.5px solid #1E7E34', cursor: 'pointer', padding: '4px 8px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 5, color: '#1E7E34', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700, letterSpacing: '0.05em' }}
                                >
                                    <Download size={13} strokeWidth={2.5} /> XLS
                                </button>
                                <button className="carrito-close-btn" onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                                    <X size={20} strokeWidth={2.5} />
                                </button>
                            </div>
                        </div>

                        {items.length === 0 ? (
                            <div style={{ padding: 60, textAlign: 'center', color: '#888', flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column' }}>
                                <ShoppingCart size={40} style={{ opacity: 0.3, marginBottom: 16 }} />
                                <p style={{ fontSize: 13 }}>No hay items en el pedido</p>
                            </div>
                        ) : (
                            <>
                                <div style={{ flex: 1, overflow: 'auto', display: 'flex', flexDirection: 'column' }}>
                                    <div>
                                        {items.map(item => (
                                            <CarritoRow key={item.id} item={item} onUpdateQty={onUpdateQty} onRemove={onRemove} />
                                        ))}
                                    </div>

                                <div style={{ padding: 20, borderTop: '2px solid #2E2E7F', backgroundColor: '#F3EEE0', flexShrink: 0 }}>
                                    {/* PDV / DESTINATARIO */}
                                    {/* DEPOSITO DE ORIGEN: solo lectura, viene del slicer del catalogo.
                                        Si hay un solo deposito activo, lo dejamos visible para que el
                                        usuario sepa de donde sale el pedido. */}
                                    {depositoNombre && (
                                        <div style={{ marginBottom: 10 }}>
                                            <label style={labelStyle}>DEPÓSITO DE ORIGEN</label>
                                            <div style={{
                                                ...inputStyle,
                                                color: '#2E2E7F',
                                                fontWeight: 700,
                                                letterSpacing: '0.04em',
                                                backgroundColor: '#F3EEE0',
                                                cursor: 'default',
                                            }}>
                                                {depositoNombre.toUpperCase()}
                                            </div>
                                        </div>
                                    )}

                                    <div style={{ marginBottom: 10 }}>
                                        <label style={labelStyle}>PDV / DESTINATARIO{asterisco}</label>
                                        <input type="text" value={cliente} onChange={(e) => setCliente(e.target.value)}
                                            placeholder="ej: Carrefour San Isidro" style={inputStyle} />
                                    </div>

                                    {/* DIRECCION DE ENTREGA */}
                                    <div style={{ marginBottom: 10 }}>
                                        <label style={labelStyle}>DIRECCIÓN DE ENTREGA{asterisco}</label>
                                        <input type="text" value={direccion} onChange={(e) => setDireccion(e.target.value)}
                                            placeholder="ej: Av. Libertador 1234, CABA" style={inputStyle} />
                                    </div>

                                    {/* CONTACTO NOMBRE + TELEFONO en fila */}
                                    <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
                                        <div style={{ flex: 1.4 }}>
                                            <label style={labelStyle}>NOMBRE CONTACTO{asterisco}</label>
                                            <input type="text" value={contactoNombre} onChange={(e) => setContactoNombre(e.target.value)}
                                                placeholder="Juan Pérez" style={inputStyle} />
                                        </div>
                                        <div style={{ flex: 1 }}>
                                            <label style={labelStyle}>TELÉFONO{asterisco}</label>
                                            <input type="tel" value={contactoTel} onChange={(e) => setContactoTel(e.target.value)}
                                                placeholder="11 1234-5678" style={inputStyle} />
                                        </div>
                                    </div>

                                    {/* DIAS DE ENTREGA (multi-select con chips) */}
                                    <div style={{ marginBottom: 10 }}>
                                        <label style={labelStyle}>DÍAS DE ENTREGA{asterisco} <span style={{ color: '#888', fontSize: 9, textTransform: 'none', letterSpacing: 0 }}>(podés elegir varios)</span></label>
                                        <div style={{ display: 'flex', gap: 4, marginTop: 6, flexWrap: 'wrap' }}>
                                            {DIAS_SEMANA.map(d => {
                                                const seleccionado = Array.isArray(diasEntrega) && diasEntrega.includes(d.key);
                                                return (
                                                    <button
                                                        key={d.key}
                                                        type="button"
                                                        onClick={() => toggleDia(d.key)}
                                                        style={{
                                                            flex: 1,
                                                            padding: '9px 4px',
                                                            border: `1.5px solid ${seleccionado ? '#2E2E7F' : '#C9C8C2'}`,
                                                            backgroundColor: seleccionado ? '#2E2E7F' : '#FFFFFF',
                                                            color: seleccionado ? '#FFFFFF' : '#888',
                                                            fontFamily: '"JetBrains Mono", monospace',
                                                            fontSize: 11,
                                                            fontWeight: 700,
                                                            letterSpacing: '0.05em',
                                                            cursor: 'pointer',
                                                            transition: 'all 0.12s',
                                                        }}
                                                    >
                                                        {d.short}
                                                    </button>
                                                );
                                            })}
                                        </div>
                                    </div>

                                    {/* FRANJA HORARIA: desde + hasta (2 dropdowns) */}
                                    <div style={{ marginBottom: 14 }}>
                                        <label style={labelStyle}>FRANJA HORARIA DE ENTREGA{asterisco}</label>
                                        <div style={{ display: 'flex', gap: 8, marginTop: 4, alignItems: 'center' }}>
                                            <select value={franjaDesde} onChange={(e) => setFranjaDesde(e.target.value)}
                                                style={{ ...selectStyle, marginTop: 0, flex: 1 }}>
                                                <option value="">Desde…</option>
                                                {HORAS_FRANJA_OPTIONS.map(h => <option key={h} value={h}>{h}</option>)}
                                            </select>
                                            <span style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#666' }}>→</span>
                                            <select value={franjaHasta} onChange={(e) => setFranjaHasta(e.target.value)}
                                                style={{ ...selectStyle, marginTop: 0, flex: 1 }}>
                                                <option value="">Hasta…</option>
                                                {HORAS_FRANJA_OPTIONS.filter(h => !franjaDesde || h > franjaDesde).map(h =>
                                                    <option key={h} value={h}>{h}</option>)}
                                            </select>
                                        </div>
                                    </div>

                                    {/* OBSERVACIONES (optional) */}
                                    <div style={{ marginBottom: 16 }}>
                                        <label style={labelStyle}>OBSERVACIONES <span style={{ color: '#888', fontSize: 9 }}>(opcional)</span></label>
                                        <textarea value={notas} onChange={(e) => setNotas(e.target.value)} rows={2}
                                            placeholder="Aclaraciones, urgencia, preferencias…"
                                            style={{ ...inputStyle, resize: 'vertical' }} />
                                    </div>

                                    <button
                                        onClick={onEnviar}
                                        disabled={!puedeEnviar}
                                        style={{
                                            width: '100%',
                                            padding: 16,
                                            backgroundColor: puedeEnviar ? '#E85050' : '#888',
                                            color: '#FAFAF7',
                                            border: 'none',
                                            fontFamily: '"JetBrains Mono", monospace',
                                            fontSize: 13,
                                            fontWeight: 600,
                                            letterSpacing: '0.1em',
                                            cursor: puedeEnviar ? 'pointer' : 'not-allowed',
                                            opacity: puedeEnviar ? 1 : 0.5,
                                            display: 'flex',
                                            alignItems: 'center',
                                            justifyContent: 'center',
                                            gap: 10,
                                        }}
                                    >
                                        <Send size={14} strokeWidth={2.5} />
                                        {enviando ? 'ENVIANDO...' : (esEdicion ? 'REENVIAR PEDIDO EDITADO' : 'ENVIAR PEDIDO POR EMAIL')}
                                    </button>
                                    {error ? (
                                        <div style={{
                                            marginTop: 12, padding: 10,
                                            border: '1.5px solid #E85050', backgroundColor: '#FEF2F2', color: '#991B1B',
                                            fontSize: 12, fontFamily: '"JetBrains Mono", monospace', lineHeight: 1.4,
                                        }}>
                                            <div style={{ fontWeight: 700, marginBottom: 4, letterSpacing: '0.05em' }}>ERROR</div>
                                            <div>{error}</div>
                                        </div>
                                    ) : !formValido ? (
                                        <div style={{
                                            fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050',
                                            textAlign: 'center', marginTop: 10, letterSpacing: '0.05em',
                                        }}>
                                            COMPLETÁ TODOS LOS CAMPOS CON * PARA ENVIAR
                                        </div>
                                    ) : (
                                        <div style={{
                                            fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#888',
                                            textAlign: 'center', marginTop: 10, letterSpacing: '0.05em',
                                        }}>
                                            {esEdicion ? `SE ENVIARA COMO EDICION DEL PEDIDO ${editadoDe}` : 'SE ENVIARÁ POR MAIL AL EQUIPO DE TRADE'}
                                        </div>
                                    )}
                                </div>
                                </div>
                            </>
                        )}
                    </>
                )}
            </div>
        </div>
        </>
    );
}

function CarritoRow({ item, onUpdateQty, onRemove }) {
    const marcaColor = MARCA_COLORS[item.m] || MARCA_COLORS['Sin marca'];
    return (
        <div style={{
            padding: '16px 24px',
            borderBottom: '1px solid #E0DED8',
            display: 'flex',
            gap: 12,
        }}>
            <div style={{ width: 60, height: 60, flexShrink: 0, border: '1px solid #2E2E7F' }}>
                <ItemImage url={item.f} alt={(item.m || "") + " " + item.c + " " + item.d} item={item} />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: marcaColor.bg, letterSpacing: '0.1em', fontWeight: 700, marginBottom: 2 }}>
                    {item.m} · {item.c}
                </div>
                <div style={{ fontSize: 12, fontWeight: 500, lineHeight: 1.3, marginBottom: 8, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {item.d}
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ display: 'flex', border: '1px solid #2E2E7F' }}>
                        <button onClick={() => onUpdateQty(item.id, item.qty - 1)} style={{ padding: '4px 8px', background: '#FFFFFF', border: 'none', cursor: 'pointer' }}>
                            <Minus size={10} strokeWidth={3} />
                        </button>
                        <span style={{ padding: '4px 12px', fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 700, minWidth: 24, textAlign: 'center' }}>
                            {item.qty}
                        </span>
                        <button onClick={() => onUpdateQty(item.id, item.qty + 1)} style={{ padding: '4px 8px', background: '#FFFFFF', border: 'none', cursor: 'pointer' }}>
                            <Plus size={10} strokeWidth={3} />
                        </button>
                    </div>
                    <button
                        onClick={() => onRemove(item.id)}
                        style={{
                            background: 'transparent',
                            border: 'none',
                            color: '#DC2626',
                            fontSize: 10,
                            fontFamily: '"JetBrains Mono", monospace',
                            letterSpacing: '0.05em',
                            cursor: 'pointer',
                            textDecoration: 'underline',
                        }}
                    >
                        QUITAR
                    </button>
                </div>
            </div>
        </div>
    );
}

function NovedadesSidebar({ novedades, onClose }) {
    const [tab, setTab] = useState('cambios');
    const { altas = [], bajas = [], cambios_stock = [], totales = {}, corrida_anterior, fecha_diff } = novedades;

    const fecha = fecha_diff ? new Date(fecha_diff).toLocaleString('es-AR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—';
    const prevDia = corrida_anterior ? corrida_anterior.replace('sulg_stock_', '').replace('.json', '') : '—';

    const tabs = [
        { id: 'cambios', label: 'Cambios', count: totales.cambios_stock || 0, color: '#E85050' },
        { id: 'altas', label: 'Altas', count: totales.altas || 0, color: '#059669' },
        { id: 'bajas', label: 'Bajas', count: totales.bajas || 0, color: '#6B7280' },
    ];

    return (
        <div
            onClick={onClose}
            style={{
                position: 'fixed', inset: 0,
                backgroundColor: 'rgba(46,46,127,0.5)',
                zIndex: 200,
                display: 'flex', justifyContent: 'flex-end',
                backdropFilter: 'blur(2px)',
            }}
        >
            <div
                onClick={(e) => e.stopPropagation()}
                className="admin-sidebar"
                style={{
                    width: '100%', maxWidth: 520,
                    backgroundColor: '#FAFAF7',
                    height: '100%', overflow: 'hidden',
                    borderLeft: '2px solid #2E2E7F',
                    display: 'flex', flexDirection: 'column',
                }}
            >
                {/* Header */}
                <div style={{ padding: '20px 24px', borderBottom: '2px solid #2E2E7F', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                    <div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.2em', fontWeight: 700 }}>
                            NOVEDADES DE STOCK
                        </div>
                        <h2 style={{ fontSize: 22, fontWeight: 700, margin: '4px 0 4px', color: '#2E2E7F' }}>
                            Desde la corrida {prevDia.slice(6, 8)}/{prevDia.slice(4, 6)}
                        </h2>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#888' }}>
                            Diff generado {fecha}
                        </div>
                    </div>
                    <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                        <X size={20} strokeWidth={2.5} />
                    </button>
                </div>

                {/* Tabs */}
                <div style={{ display: 'flex', borderBottom: '1px solid #E0DED8', backgroundColor: '#F3EEE0' }}>
                    {tabs.map(t => (
                        <button
                            key={t.id}
                            onClick={() => setTab(t.id)}
                            style={{
                                flex: 1,
                                padding: '14px 8px',
                                background: tab === t.id ? '#FAFAF7' : 'transparent',
                                border: 'none',
                                borderBottom: tab === t.id ? `3px solid ${t.color}` : '3px solid transparent',
                                cursor: 'pointer',
                                fontFamily: '"JetBrains Mono", monospace',
                                fontSize: 12,
                                fontWeight: tab === t.id ? 700 : 500,
                                color: tab === t.id ? '#2E2E7F' : '#888',
                                letterSpacing: '0.05em',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                gap: 8,
                                transition: 'all 0.15s',
                            }}
                        >
                            <span>{t.label.toUpperCase()}</span>
                            <span style={{
                                backgroundColor: tab === t.id ? t.color : '#DDD',
                                color: tab === t.id ? '#FFF' : '#666',
                                padding: '2px 8px',
                                borderRadius: 4,
                                fontSize: 11,
                                fontWeight: 700,
                                minWidth: 22,
                                textAlign: 'center',
                            }}>
                                {t.count}
                            </span>
                        </button>
                    ))}
                </div>

                {/* Contenido */}
                <div style={{ flex: 1, overflow: 'auto' }}>
                    {tab === 'cambios' && (
                        cambios_stock.length === 0 ? (
                            <EmptyNovedad texto="Sin cambios de stock desde la corrida anterior." />
                        ) : (
                            <div>
                                {cambios_stock.map((c) => (
                                    <CambioRow key={c.codigo} cambio={c} />
                                ))}
                            </div>
                        )
                    )}
                    {tab === 'altas' && (
                        altas.length === 0 ? (
                            <EmptyNovedad texto="Sin altas nuevas." />
                        ) : (
                            <div>
                                {altas.map((it) => (
                                    <NovedadItemRow key={it.c} item={it} tipo="alta" />
                                ))}
                            </div>
                        )
                    )}
                    {tab === 'bajas' && (
                        bajas.length === 0 ? (
                            <EmptyNovedad texto="Sin bajas." />
                        ) : (
                            <div>
                                {bajas.map((it) => (
                                    <NovedadItemRow key={it.c} item={it} tipo="baja" />
                                ))}
                            </div>
                        )
                    )}
                </div>
            </div>
        </div>
    );
}

function EmptyNovedad({ texto }) {
    return (
        <div style={{ padding: 60, textAlign: 'center', color: '#999', fontSize: 13, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
            <Check size={40} style={{ opacity: 0.3 }} />
            <p style={{ margin: 0 }}>{texto}</p>
        </div>
    );
}

function CambioRow({ cambio }) {
    const { codigo, descripcion, marca, antes, despues, delta } = cambio;
    const isPos = delta > 0;
    const color = isPos ? '#059669' : '#DC2626';
    const marcaColor = MARCA_COLORS[marca] || MARCA_COLORS['Sin marca'];
    return (
        <div style={{ padding: '14px 24px', borderBottom: '1px solid #E0DED8', display: 'flex', alignItems: 'center', gap: 14 }}>
            <div style={{ width: 56, height: 56, flexShrink: 0 }}>
                <ItemImage alt={codigo} item={{ c: codigo }} size="novedad" />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 2 }}>
                    <span style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 700, color: '#2E2E7F' }}>{codigo}</span>
                    <span style={{ fontSize: 10, padding: '1px 6px', backgroundColor: marcaColor.bg, color: marcaColor.fg, fontFamily: '"JetBrains Mono", monospace', letterSpacing: '0.05em', fontWeight: 700 }}>{marca || 'Sin marca'}</span>
                </div>
                <div style={{ fontSize: 13, color: '#1A1A40', lineHeight: 1.3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {descripcion}
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#666', marginTop: 4 }}>
                    {antes.toLocaleString('es-AR')} → {despues.toLocaleString('es-AR')}
                </div>
            </div>
            <div style={{ textAlign: 'right' }}>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 16, fontWeight: 700, color }}>
                    {isPos ? '+' : ''}{delta.toLocaleString('es-AR')}
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#888', letterSpacing: '0.05em' }}>
                    {isPos ? 'MÁS STOCK' : 'MENOS STOCK'}
                </div>
            </div>
        </div>
    );
}

function NovedadItemRow({ item, tipo }) {
    const marcaColor = MARCA_COLORS[item.m] || MARCA_COLORS['Sin marca'];
    const accent = tipo === 'alta' ? '#059669' : '#6B7280';
    const label = tipo === 'alta' ? 'DISPONIBLE' : 'TENÍA';
    return (
        <div style={{ padding: '14px 24px', borderBottom: '1px solid #E0DED8', borderLeft: `3px solid ${accent}`, display: 'flex', alignItems: 'center', gap: 14 }}>
            <div style={{ width: 56, height: 56, flexShrink: 0 }}>
                <ItemImage alt={item.c} item={item} size="novedad" />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 2 }}>
                    <span style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 700, color: '#2E2E7F' }}>{item.c}</span>
                    <span style={{ fontSize: 10, padding: '1px 6px', backgroundColor: marcaColor.bg, color: marcaColor.fg, fontFamily: '"JetBrains Mono", monospace', letterSpacing: '0.05em', fontWeight: 700 }}>{item.m || 'Sin marca'}</span>
                </div>
                <div style={{ fontSize: 13, color: '#1A1A40', lineHeight: 1.3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {item.d}
                </div>
            </div>
            <div style={{ textAlign: 'right' }}>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 16, fontWeight: 700, color: '#2E2E7F' }}>
                    {(item.a || 0).toLocaleString('es-AR')}
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: accent, letterSpacing: '0.08em', fontWeight: 700 }}>
                    {label}
                </div>
            </div>
        </div>
    );
}

function AdminPedidosSidebar({ usuario, onClose }) {
    const [estado, setEstado] = useState('');
    const [pedidos, setPedidos] = useState([]);
    const [resumenOperativo, setResumenOperativo] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [exporting, setExporting] = useState(false);
    const [selected, setSelected] = useState(null);
    const [despachandoId, setDespachandoId] = useState('');
    const [despachoError, setDespachoError] = useState('');

    const estados = [
        { id: '', label: 'Todos' },
        { id: 'pendiente', label: 'Pendiente' },
        { id: 'aprobado', label: 'Aprobado' },
        { id: 'despachado', label: 'Despachado' },
        { id: 'rechazado', label: 'Rechazado' },
        { id: 'editado', label: 'Editado' },
    ];

    const puedeDespachar = (pedido) => {
        if (!pedido) return false;
        if ((pedido.estado || '').toLowerCase() !== 'aprobado') return false;
        if ((pedido.reserva_estado || '').toLowerCase() !== 'reservado') return false;
        if (usuario?.admin) return true;
        const permitidos = (usuario?.depositos_operador || []).map(Number);
        return permitidos.includes(Number(pedido.deposito_id || 1));
    };

    const handleDespachar = async (pedido) => {
        if (!pedido || !puedeDespachar(pedido)) return;
        const numero = pedido.numero_pedido || pedido.pedido_id;
        const ok = window.confirm(
            `Despachar pedido ${numero}?\n\nEsta acción registra la SALIDA de stock por todos los items y no se puede deshacer.`
        );
        if (!ok) return;
        setDespachandoId(pedido.pedido_id);
        setDespachoError('');
        try {
            await apiCall(`/api/pedido/${encodeURIComponent(pedido.pedido_id)}/despachar`, { method: 'POST' });
            setSelected(null);
            cargar();
        } catch (err) {
            setDespachoError(err.message || 'No se pudo despachar el pedido.');
        } finally {
            setDespachandoId('');
        }
    };

    const cargar = () => {
        setLoading(true);
        setError('');
        const qs = new URLSearchParams({ limit: '200' });
        if (estado) qs.set('estado', estado);
        apiCall(`/api/pedidos?${qs.toString()}`)
            .then(data => {
                setPedidos(Array.isArray(data.items) ? data.items : []);
                setResumenOperativo(data.resumen || null);
            })
            .catch(err => setError(err.message || 'No se pudieron cargar los pedidos.'))
            .finally(() => setLoading(false));
    };

    const exportarXlsx = async () => {
        setExporting(true);
        setError('');
        const qs = new URLSearchParams({ limit: '200' });
        if (estado) qs.set('estado', estado);
        try {
            await downloadFile(`/api/pedidos/export.xlsx?${qs.toString()}`, 'historial_solicitudes.xlsx');
        } catch (err) {
            setError(err.message || 'No se pudo exportar el historial.');
        } finally {
            setExporting(false);
        }
    };

    useEffect(() => {
        cargar();
    }, [estado]);

    const resumen = pedidos.reduce((acc, p) => {
        const key = (p.estado || 'pendiente').toLowerCase();
        acc[key] = (acc[key] || 0) + 1;
        return acc;
    }, {});
    const resumenEstados = resumenOperativo?.por_estado || resumen;
    const acciones = resumenOperativo?.acciones || {};
    const depositosCriticos = resumenOperativo?.por_deposito || [];
    const kpis = [
        {
            label: 'Pendientes',
            value: acciones.pendientes_aprobacion ?? (resumenEstados.pendiente || 0),
            detail: 'requieren decision',
            color: '#D97706',
        },
        {
            label: 'Para despachar',
            value: acciones.aprobados_para_despachar ?? pedidos.filter(p => (p.estado || '').toLowerCase() === 'aprobado' && (p.reserva_estado || '').toLowerCase() === 'reservado').length,
            detail: 'aprobados con reserva',
            color: '#2E2E7F',
        },
        {
            label: 'Reservas',
            value: acciones.reservas_vigentes ?? pedidos.filter(p => (p.reserva_estado || '').toLowerCase() === 'reservado').length,
            detail: 'stock comprometido',
            color: '#059669',
        },
        {
            label: 'Unidades',
            value: resumenOperativo?.total_unidades ?? pedidos.reduce((sum, p) => sum + Number(p.total_unidades || 0), 0),
            detail: 'en pedidos visibles',
            color: '#E85050',
        },
    ];

    return (
        <div
            onClick={onClose}
            style={{
                position: 'fixed', inset: 0,
                backgroundColor: 'rgba(46,46,127,0.5)',
                zIndex: 220,
                display: 'flex', justifyContent: 'flex-end',
                backdropFilter: 'blur(2px)',
            }}
        >
            <div
                onClick={(e) => e.stopPropagation()}
                style={{
                    width: '100%', maxWidth: 760,
                    backgroundColor: '#FAFAF7',
                    height: '100%', overflow: 'hidden',
                    borderLeft: '2px solid #2E2E7F',
                    display: 'flex', flexDirection: 'column',
                }}
            >
                <div className="admin-panel-header" style={{ padding: '20px 24px', borderBottom: '2px solid #2E2E7F', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16 }}>
                    <div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.2em', fontWeight: 700 }}>
                            ADMIN · PEDIDOS
                        </div>
                        <h2 style={{ fontSize: 22, fontWeight: 700, margin: '4px 0 4px', color: '#2E2E7F' }}>
                            Historial de solicitudes
                        </h2>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#6B6B7E' }}>
                            {loading ? 'Cargando...' : `${pedidos.length} pedidos visibles`}
                            {!loading && (
                                <span> · P {resumenEstados.pendiente || 0} · A {resumenEstados.aprobado || 0} · D {resumenEstados.despachado || 0} · R {resumenEstados.rechazado || 0}</span>
                            )}
                        </div>
                    </div>
                    <div className="admin-panel-actions" style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        <button
                            onClick={exportarXlsx}
                            disabled={exporting}
                            title="Descargar XLSX"
                            style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', cursor: exporting ? 'wait' : 'pointer', padding: '8px 10px', color: '#2E2E7F', display: 'flex', alignItems: 'center', gap: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                        >
                            <Download size={13} strokeWidth={2.5} />
                            DESCARGAR
                        </button>
                        <button
                            onClick={cargar}
                            title="Actualizar"
                            style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', cursor: 'pointer', padding: '8px 10px', color: '#2E2E7F', display: 'flex', alignItems: 'center', gap: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                        >
                            <RefreshCw size={13} strokeWidth={2.5} />
                            REFRESH
                        </button>
                        <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                            <X size={20} strokeWidth={2.5} />
                        </button>
                    </div>
                </div>

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', padding: '14px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: '#F3EEE0' }}>
                    {estados.map(e => (
                        <button
                            key={e.id || 'todos'}
                            onClick={() => setEstado(e.id)}
                            style={{
                                padding: '8px 12px',
                                border: `1.5px solid ${estado === e.id ? '#2E2E7F' : '#C9C8C2'}`,
                                backgroundColor: estado === e.id ? '#2E2E7F' : '#FFFFFF',
                                color: estado === e.id ? '#FFFFFF' : '#1A1A40',
                                fontFamily: '"JetBrains Mono", monospace',
                                fontSize: 11,
                                fontWeight: 700,
                                cursor: 'pointer',
                                letterSpacing: '0.06em',
                            }}
                        >
                            {e.label.toUpperCase()}
                        </button>
                    ))}
                </div>

                {!loading && !error && (
                    <div style={{ padding: '16px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: '#FFFFFF', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(132px, 1fr))', gap: 10 }}>
                        {kpis.map(kpi => (
                            <div key={kpi.label} style={{ border: `1.5px solid ${kpi.color}`, backgroundColor: '#FAFAF7', padding: '12px 14px', minHeight: 86 }}>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: kpi.color, letterSpacing: '0.12em', fontWeight: 800, textTransform: 'uppercase' }}>
                                    {kpi.label}
                                </div>
                                <div style={{ fontSize: 26, lineHeight: 1, fontWeight: 800, color: '#1A1A40', marginTop: 8 }}>
                                    {Number(kpi.value || 0).toLocaleString('es-AR')}
                                </div>
                                <div style={{ fontSize: 11, color: '#6B6B7E', marginTop: 7 }}>
                                    {kpi.detail}
                                </div>
                            </div>
                        ))}
                        <div style={{ border: '1.5px solid #E0DED8', backgroundColor: '#FAFAF7', padding: '12px 14px', minHeight: 86 }}>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', letterSpacing: '0.12em', fontWeight: 800, textTransform: 'uppercase' }}>
                                Depositos activos
                            </div>
                            <div style={{ display: 'grid', gap: 4, marginTop: 8 }}>
                                {(depositosCriticos.length ? depositosCriticos.slice(0, 2) : [{ deposito: 'Sin datos', pedidos: 0, para_despachar: 0 }]).map(dep => (
                                    <div key={dep.deposito} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#1A1A40' }}>
                                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{dep.deposito}</span>
                                        <b>{dep.para_despachar || 0} desp. / {dep.pedidos || 0} ped.</b>
                                    </div>
                                ))}
                            </div>
                        </div>
                    </div>
                )}

                <div style={{ flex: 1, overflow: 'auto' }}>
                    {error ? (
                        <div style={{ margin: 24, padding: 14, border: '1.5px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 13, lineHeight: 1.4 }}>
                            <b>Error:</b> {error}
                        </div>
                    ) : loading ? (
                        <div style={{ padding: 60, textAlign: 'center', color: '#6B6B7E', fontFamily: '"JetBrains Mono", monospace', fontSize: 12, letterSpacing: '0.12em' }}>
                            CARGANDO PEDIDOS...
                        </div>
                    ) : pedidos.length === 0 ? (
                        <div style={{ padding: 60, textAlign: 'center', color: '#999', fontSize: 13 }}>
                            No hay pedidos para el filtro seleccionado.
                        </div>
                    ) : (
                        <div>
                            {pedidos.map(p => (
                                <PedidoAdminRow
                                    key={p.pedido_id || p.numero_pedido}
                                    pedido={p}
                                    puedeDespachar={puedeDespachar(p)}
                                    despachando={despachandoId === p.pedido_id}
                                    onDespachar={(ev) => { ev.stopPropagation(); handleDespachar(p); }}
                                    onOpen={() => setSelected(p)}
                                />
                            ))}
                        </div>
                    )}
                </div>
            </div>
            {selected && (
                <PedidoDetalleModal
                    pedido={selected}
                    puedeDespachar={puedeDespachar(selected)}
                    despachando={despachandoId === selected.pedido_id}
                    onDespachar={() => handleDespachar(selected)}
                    despachoError={despachoError}
                    onClose={() => setSelected(null)}
                />
            )}
        </div>
    );
}

function AdminStockSidebar({ onClose }) {
    const [activeTab, setActiveTab] = useState('inventario');
    const [query, setQuery] = useState('');
    const [soloDisponible, setSoloDisponible] = useState(false);
    const [depositos, setDepositos] = useState([]);
    const [depositoSeleccionado, setDepositoSeleccionado] = useState('1');
    const [stock, setStock] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [exporting, setExporting] = useState(false);
    const [selected, setSelected] = useState(null);
    const [productForm, setProductForm] = useState(null);
    const [movimientos, setMovimientos] = useState([]);
    const [loadingMovs, setLoadingMovs] = useState(false);
    const [errorMovs, setErrorMovs] = useState('');
    const [productoOpciones, setProductoOpciones] = useState({
        marcas: [],
        tipos: [],
        categorias: [],
        rubros: [],
        subrubros: [],
        canales: [],
        unidades: ['Unidades'],
        estados: ['BORRADOR', 'ACTIVO', 'INACTIVO'],
        motivos_producto: MOTIVOS_PRODUCTO_DEFAULT,
    });
    const vistaConsolidada = depositoSeleccionado === '0';
    const depositosActivos = depositos.filter(dep => dep.activo !== false);
    const depositoActual = vistaConsolidada
        ? { id: 0, nombre: 'Consolidado', codigo: 'CONSOLIDADO' }
        : (depositosActivos.find(dep => String(dep.id) === depositoSeleccionado) || { id: Number(depositoSeleccionado || 1), nombre: 'DEPOSITO BUENOS AIRES', codigo: 'BUENOS_AIRES' });

    const buildStockQuery = () => {
        const qs = new URLSearchParams({ limit: '300' });
        if (query.trim()) qs.set('q', query.trim());
        if (soloDisponible) qs.set('solo_disponible', 'true');
        qs.set('deposito_id', depositoSeleccionado);
        if (vistaConsolidada) qs.set('vista', 'consolidado');
        return qs;
    };

    const cargarMovimientos = (item) => {
        setMovimientos([]);
        setErrorMovs('');
        setLoadingMovs(true);
        const qs = new URLSearchParams({ limit: '50', deposito_id: depositoSeleccionado });
        if (vistaConsolidada) qs.set('vista', 'consolidado');
        return apiCall(`/api/admin/stock/${encodeURIComponent(item.codigo_externo)}/movimientos?${qs.toString()}`)
            .then(data => setMovimientos(Array.isArray(data.items) ? data.items : []))
            .catch(err => setErrorMovs(err.message || 'No se pudieron cargar los movimientos.'))
            .finally(() => setLoadingMovs(false));
    };

    const cargar = () => {
        setLoading(true);
        setError('');
        setSelected(null);
        setProductForm(null);
        setMovimientos([]);
        setErrorMovs('');
        const qs = buildStockQuery();
        return apiCall(`/api/admin/stock?${qs.toString()}`)
            .then(data => setStock(Array.isArray(data.items) ? data.items : []))
            .catch(err => setError(err.message || 'No se pudo cargar el stock.'))
            .finally(() => setLoading(false));
    };

    const exportarXlsx = async () => {
        setExporting(true);
        setError('');
        const qs = buildStockQuery();
        try {
            await downloadFile(`/api/admin/stock/export.xlsx?${qs.toString()}`, 'inventario_wms.xlsx');
        } catch (err) {
            setError(err.message || 'No se pudo exportar el inventario.');
        } finally {
            setExporting(false);
        }
    };

    const cargarDepositos = () => {
        return apiCall('/api/admin/depositos?solo_activos=false')
            .then(data => {
                const rows = Array.isArray(data.items) ? data.items : [];
                setDepositos(rows);
                const activos = rows.filter(dep => dep.activo !== false);
                if (activos.length && !activos.some(dep => String(dep.id) === depositoSeleccionado)) {
                    setDepositoSeleccionado(String(activos[0].id));
                }
            })
            .catch(() => {});
    };

    useEffect(() => {
        cargarDepositos();
        apiCall('/api/admin/productos/opciones')
            .then(data => setProductoOpciones({
                marcas: Array.isArray(data.marcas) ? data.marcas : [],
                tipos: Array.isArray(data.tipos) ? data.tipos : [],
                categorias: Array.isArray(data.categorias) ? data.categorias : [],
                rubros: Array.isArray(data.rubros) ? data.rubros : [],
                subrubros: Array.isArray(data.subrubros) ? data.subrubros : [],
                canales: Array.isArray(data.canales) ? data.canales : [],
                unidades: Array.isArray(data.unidades) && data.unidades.length ? data.unidades : ['Unidades'],
                estados: Array.isArray(data.estados) && data.estados.length ? data.estados : ['BORRADOR', 'ACTIVO', 'INACTIVO'],
                motivos_producto: Array.isArray(data.motivos_producto) && data.motivos_producto.length ? data.motivos_producto : MOTIVOS_PRODUCTO_DEFAULT,
            }))
            .catch(() => {});
    }, []);

    useEffect(() => {
        cargar();
    }, [soloDisponible, depositoSeleccionado]);

    const seleccionar = (item) => {
        setProductForm(null);
        setSelected(item);
        cargarMovimientos(item);
    };

    const refrescarStock = async (codigoSeleccionado = '') => {
        const qs = buildStockQuery();
        const data = await apiCall(`/api/admin/stock?${qs.toString()}`);
        const rows = Array.isArray(data.items) ? data.items : [];
        setStock(rows);
        if (!codigoSeleccionado) return null;
        return rows.find(it => it.codigo_externo === codigoSeleccionado) || null;
    };

    const crearMovimiento = async (payload) => {
        if (!selected) throw new Error('Selecciona un producto antes de registrar un movimiento.');

        if (vistaConsolidada) throw new Error('Elegi un deposito concreto para registrar movimientos.');

        const codigo = selected.codigo_externo;
        await apiCall(`/api/admin/stock/${encodeURIComponent(codigo)}/movimientos?deposito_id=${encodeURIComponent(depositoSeleccionado)}`, {
            method: 'POST',
            body: payload,
        });

        const actualizado = await refrescarStock(codigo);
        if (actualizado) {
            setSelected(actualizado);
            await cargarMovimientos(actualizado);
        } else {
            setSelected(null);
            setMovimientos([]);
            setErrorMovs('');
        }
    };

    const guardarProducto = async (payload, mode, codigoOriginal = '') => {
        if (mode === 'create' && vistaConsolidada) {
            throw new Error('Elegi un deposito concreto para crear productos con stock inicial.');
        }
        const path = mode === 'create'
            ? `/api/admin/productos?deposito_id=${encodeURIComponent(depositoSeleccionado)}`
            : `/api/admin/productos/${encodeURIComponent(codigoOriginal)}`;
        const method = mode === 'create' ? 'POST' : 'PUT';

        await apiCall(path, { method, body: payload });

        const codigo = mode === 'create' ? payload.codigo_externo : codigoOriginal;
        const actualizado = await refrescarStock(codigo);
        setProductForm(null);
        if (actualizado) {
            setSelected(actualizado);
            await cargarMovimientos(actualizado);
        } else {
            setSelected(null);
            setMovimientos([]);
            setErrorMovs('');
        }
    };

    const sugerirCodigoProducto = async ({ marca, tipo, origenCodigo }) => {
        const qs = new URLSearchParams();
        if (marca) qs.set('marca', marca);
        if (tipo) qs.set('tipo', tipo);
        if (origenCodigo) qs.set('origen_codigo', origenCodigo);
        return apiCall(`/api/admin/productos/sugerir-codigo?${qs.toString()}`);
    };

    const guardarDeposito = async (payload, depositoId = null) => {
        const path = depositoId
            ? `/api/admin/depositos/${encodeURIComponent(depositoId)}`
            : '/api/admin/depositos';
        const method = depositoId ? 'PUT' : 'POST';
        await apiCall(path, { method, body: payload });
        await cargarDepositos();
    };

    const transferirStock = async (payload) => {
        await apiCall('/api/admin/stock/transferencias', {
            method: 'POST',
            body: payload,
        });
        const actualizado = await refrescarStock(payload.codigo_externo);
        if (actualizado) {
            setSelected(actualizado);
            await cargarMovimientos(actualizado);
        }
    };

    const totalUnidades = stock.reduce((acc, it) => acc + Number(it.stock_total || 0), 0);
    const totalReservado = stock.reduce((acc, it) => acc + Number(it.stock_reservado || 0), 0);
    const totalDisponible = stock.reduce((acc, it) => acc + Number(it.stock_disponible || 0), 0);

    return (
        <div
            onClick={onClose}
            style={{
                position: 'fixed', inset: 0,
                backgroundColor: 'rgba(46,46,127,0.5)',
                zIndex: 220,
                display: 'flex', justifyContent: 'flex-end',
                backdropFilter: 'blur(2px)',
            }}
        >
            <div
                onClick={(e) => e.stopPropagation()}
                style={{
                    width: '100%', maxWidth: 980,
                    backgroundColor: '#FAFAF7',
                    height: '100%', overflow: 'hidden',
                    borderLeft: '2px solid #2E2E7F',
                    display: 'flex', flexDirection: 'column',
                }}
            >
                <div className="admin-panel-header" style={{ padding: '20px 24px', borderBottom: '2px solid #2E2E7F', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16 }}>
                    <div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.2em', fontWeight: 700 }}>
                            ADMIN - STOCK
                        </div>
                        <h2 style={{ fontSize: 22, fontWeight: 700, margin: '4px 0 4px', color: '#2E2E7F' }}>
                            Inventario WMS
                        </h2>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#6B6B7E' }}>
                            {loading ? 'Cargando...' : `${depositoActual.nombre} - ${stock.length} productos - ${totalUnidades.toLocaleString('es-AR')} total - ${totalReservado.toLocaleString('es-AR')} reservado - ${totalDisponible.toLocaleString('es-AR')} disponible`}
                        </div>
                    </div>
                    <div className="admin-panel-actions" style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        <button
                            onClick={exportarXlsx}
                            disabled={exporting}
                            title="Descargar XLSX"
                            style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', cursor: exporting ? 'wait' : 'pointer', padding: '8px 10px', color: '#2E2E7F', display: 'flex', alignItems: 'center', gap: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                        >
                            <Download size={13} strokeWidth={2.5} />
                            DESCARGAR
                        </button>
                        <button
                            disabled={vistaConsolidada}
                            onClick={() => { setSelected(null); setMovimientos([]); setErrorMovs(''); setProductForm({ mode: 'create', item: null }); }}
                            title={vistaConsolidada ? 'Elegi un deposito para crear productos' : 'Nuevo producto'}
                            style={{ background: vistaConsolidada ? '#A3A3B5' : '#2E2E7F', border: `1.5px solid ${vistaConsolidada ? '#A3A3B5' : '#2E2E7F'}`, cursor: vistaConsolidada ? 'not-allowed' : 'pointer', padding: '8px 10px', color: '#FFFFFF', display: 'flex', alignItems: 'center', gap: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                        >
                            <Plus size={13} strokeWidth={2.5} />
                            NUEVO
                        </button>
                        <button
                            onClick={cargar}
                            title="Actualizar"
                            style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', cursor: 'pointer', padding: '8px 10px', color: '#2E2E7F', display: 'flex', alignItems: 'center', gap: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                        >
                            <RefreshCw size={13} strokeWidth={2.5} />
                            REFRESH
                        </button>
                        <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                            <X size={20} strokeWidth={2.5} />
                        </button>
                    </div>
                </div>

                <div className="admin-stock-filters" style={{ padding: '14px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: '#F3EEE0', display: 'grid', gridTemplateColumns: '190px minmax(220px, 1fr) auto auto', gap: 10, alignItems: 'end' }}>
                    <div>
                        <label style={{ display: 'block', marginBottom: 4, fontFamily: '"JetBrains Mono", monospace', fontSize: 9, fontWeight: 800, color: '#2E2E7F', letterSpacing: '0.12em' }}>
                            DEPOSITO
                        </label>
                        <select
                            value={depositoSeleccionado}
                            onChange={(e) => setDepositoSeleccionado(e.target.value)}
                            style={{ width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: '9px 8px', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 800, color: '#1A1A40', outline: 'none' }}
                        >
                            <option value="0">CONSOLIDADO</option>
                            {(depositosActivos.length ? depositosActivos : [{ id: 1, nombre: 'DEPOSITO BUENOS AIRES', codigo: 'BUENOS_AIRES' }]).map(dep => (
                                <option key={dep.id} value={String(dep.id)}>
                                    {(dep.codigo || `DEP ${dep.id}`).toUpperCase()}
                                </option>
                            ))}
                        </select>
                    </div>
                    <div style={{ position: 'relative' }}>
                        <Search size={14} style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)', color: '#888', pointerEvents: 'none' }} />
                        <input
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter') cargar(); }}
                            placeholder="Buscar codigo o descripcion"
                            style={{ width: '100%', boxSizing: 'border-box', padding: '10px 12px 10px 36px', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', fontSize: 13, outline: 'none' }}
                        />
                    </div>
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 700, color: '#2E2E7F', whiteSpace: 'nowrap' }}>
                        <input
                            type="checkbox"
                            checked={soloDisponible}
                            onChange={(e) => setSoloDisponible(e.target.checked)}
                            style={{ width: 16, height: 16, accentColor: '#2E2E7F' }}
                        />
                        DISPONIBLE
                    </label>
                    <button
                        onClick={cargar}
                        style={{ padding: '10px 14px', border: '1.5px solid #2E2E7F', backgroundColor: '#2E2E7F', color: '#FFFFFF', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 700, cursor: 'pointer', letterSpacing: '0.06em' }}
                    >
                        BUSCAR
                    </button>
                </div>

                <div className="admin-tabs" style={{ display: 'flex', gap: 8, padding: '10px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: '#FFFFFF' }}>
                    {[
                        ['inventario', 'INVENTARIO'],
                        ['depositos', 'DEPOSITOS'],
                        ['transferencias', 'TRANSFERENCIAS'],
                    ].map(([id, label]) => (
                        <button
                            key={id}
                            onClick={() => setActiveTab(id)}
                            style={{
                                border: '1.5px solid #2E2E7F',
                                backgroundColor: activeTab === id ? '#2E2E7F' : '#FFFFFF',
                                color: activeTab === id ? '#FFFFFF' : '#2E2E7F',
                                padding: '8px 10px',
                                cursor: 'pointer',
                                fontFamily: '"JetBrains Mono", monospace',
                                fontSize: 10,
                                fontWeight: 900,
                                letterSpacing: '0.08em',
                            }}
                        >
                            {label}
                        </button>
                    ))}
                </div>

                {activeTab === 'depositos' ? (
                    <DepositosAdminPanel
                        depositos={depositos}
                        onSave={guardarDeposito}
                        onRefresh={cargarDepositos}
                    />
                ) : activeTab === 'transferencias' ? (
                    <TransferenciasAdminPanel
                        depositos={depositosActivos}
                        selected={selected}
                        depositoSeleccionado={depositoSeleccionado}
                        onTransfer={transferirStock}
                    />
                ) : (
                <div className="admin-stock-body" style={{ flex: 1, minHeight: 0, display: 'grid', gridTemplateColumns: (selected || productForm) ? 'minmax(0, 1fr) 360px' : '1fr' }}>
                    <div style={{ overflow: 'auto' }}>
                        {error ? (
                            <div style={{ margin: 24, padding: 14, border: '1.5px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 13, lineHeight: 1.4 }}>
                                <b>Error:</b> {error}
                            </div>
                        ) : loading ? (
                            <div style={{ padding: 60, textAlign: 'center', color: '#6B6B7E', fontFamily: '"JetBrains Mono", monospace', fontSize: 12, letterSpacing: '0.12em' }}>
                                CARGANDO STOCK...
                            </div>
                        ) : stock.length === 0 ? (
                            <div style={{ padding: 60, textAlign: 'center', color: '#999', fontSize: 13 }}>
                                No hay productos para el filtro seleccionado.
                            </div>
                        ) : (
                            <div className="admin-table-scroll">
                                <div style={{ display: 'grid', gridTemplateColumns: '120px minmax(220px, 1fr) 120px 110px 92px 92px 92px 34px', gap: 10, padding: '10px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: '#FFFFFF', position: 'sticky', top: 0, zIndex: 1, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, letterSpacing: '0.08em', color: '#6B6B7E', fontWeight: 800 }}>
                                    <div>CODIGO</div>
                                    <div>DESCRIPCION</div>
                                    <div>MARCA</div>
                                    <div>TIPO</div>
                                    <div style={{ textAlign: 'right' }}>TOTAL</div>
                                    <div style={{ textAlign: 'right' }}>RES.</div>
                                    <div style={{ textAlign: 'right' }}>DISP.</div>
                                    <div />
                                </div>
                                {stock.map(item => (
                                    <StockAdminRow
                                        key={item.producto_id || item.codigo_externo}
                                        item={item}
                                        active={selected?.codigo_externo === item.codigo_externo}
                                        onOpen={() => seleccionar(item)}
                                    />
                                ))}
                            </div>
                        )}
                    </div>

                    {productForm ? (
                        <ProductoAdminFormPanel
                            mode={productForm.mode}
                            item={productForm.item}
                            opciones={productoOpciones}
                            onSuggestCodigo={sugerirCodigoProducto}
                            onSave={guardarProducto}
                            onClose={() => setProductForm(null)}
                            depositoLabel={depositoActual.nombre}
                        />
                    ) : selected && (
                        <StockMovimientosPanel
                            item={selected}
                            movimientos={movimientos}
                            loading={loadingMovs}
                            error={errorMovs}
                            onCreateMovimiento={crearMovimiento}
                            onEditProducto={() => setProductForm({ mode: 'edit', item: selected })}
                            onClose={() => setSelected(null)}
                            readOnlyAjustes={vistaConsolidada}
                            depositoLabel={depositoActual.nombre}
                        />
                    )}
                </div>
                )}
            </div>
        </div>
    );
}

function StockAdminRow({ item, active, onOpen }) {
    const disponible = Number(item.stock_disponible || 0);
    const reservado = Number(item.stock_reservado || 0);
    const disponibleColor = disponible > 0 ? '#059669' : '#DC2626';
    const activo = item.activo !== false;

    return (
        <button
            onClick={onOpen}
            style={{
                width: '100%',
                border: 'none',
                borderBottom: '1px solid #E0DED8',
                backgroundColor: active ? '#EEF2FF' : '#FAFAF7',
                cursor: 'pointer',
                opacity: activo ? 1 : 0.62,
                display: 'grid',
                gridTemplateColumns: '120px minmax(220px, 1fr) 120px 110px 92px 92px 92px 34px',
                gap: 10,
                alignItems: 'center',
                padding: '12px 24px',
                textAlign: 'left',
            }}
        >
            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 800, color: '#2E2E7F', overflowWrap: 'anywhere' }}>
                {item.codigo_externo}
            </div>
            <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 700, color: '#1A1A40', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {item.descripcion || '-'}
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', marginTop: 3 }}>
                    {item.canal || 'SIN CANAL'} - {item.unidad || 'Unidades'}{Number(item.depositos_count || 0) > 1 ? ` - ${Number(item.depositos_count || 0)} DEP.` : ''}{activo ? '' : ' - INACTIVO'}
                </div>
            </div>
            <div style={{ fontSize: 12, color: '#1A1A40', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.marca || '-'}</div>
            <div style={{ fontSize: 12, color: '#6B6B7E', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.tipo || '-'}</div>
            <StockNumber value={item.stock_total} color="#1A1A40" />
            <StockNumber value={reservado} color={reservado > 0 ? '#D97706' : '#6B6B7E'} />
            <StockNumber value={disponible} color={disponibleColor} />
            <Eye size={15} strokeWidth={2.5} color="#2E2E7F" />
        </button>
    );
}

function DepositosAdminPanel({ depositos, onSave, onRefresh }) {
    const [editing, setEditing] = useState(null);
    const [nombre, setNombre] = useState('');
    const [codigo, setCodigo] = useState('');
    const [activo, setActivo] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState('');
    const [ok, setOk] = useState('');
    const labelStyle = {
        display: 'block',
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 10,
        letterSpacing: '0.08em',
        fontWeight: 800,
        color: '#6B6B7E',
        marginBottom: 5,
    };

    const startEdit = (dep) => {
        setEditing(dep);
        setNombre(dep.nombre || '');
        setCodigo(dep.codigo || '');
        setActivo(dep.activo !== false);
        setError('');
        setOk('');
    };

    const resetForm = () => {
        setEditing(null);
        setNombre('');
        setCodigo('');
        setActivo(true);
        setError('');
        setOk('');
    };

    const submit = async (e) => {
        e.preventDefault();
        setError('');
        setOk('');
        const nombreTrim = nombre.trim();
        const codigoTrim = codigo.trim().toUpperCase();
        if (nombreTrim.length < 3) {
            setError('El nombre debe tener al menos 3 caracteres.');
            return;
        }
        if (!/^[A-Z0-9_-]{2,30}$/.test(codigoTrim)) {
            setError('El codigo debe tener 2 a 30 caracteres: letras, numeros, _ o -.');
            return;
        }
        setSubmitting(true);
        try {
            await onSave({ nombre: nombreTrim, codigo: codigoTrim, activo }, editing?.id || null);
            const okText = editing ? 'Deposito actualizado.' : 'Deposito creado.';
            resetForm();
            setOk(okText);
        } catch (err) {
            setError(err.message || 'No se pudo guardar el deposito.');
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div style={{ flex: 1, minHeight: 0, display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 340px', overflow: 'hidden' }}>
            <div style={{ overflow: 'auto' }}>
                <div style={{ display: 'grid', gridTemplateColumns: '120px minmax(220px, 1fr) 100px 90px', gap: 10, padding: '10px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: '#FFFFFF', position: 'sticky', top: 0, zIndex: 1, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, letterSpacing: '0.08em', color: '#6B6B7E', fontWeight: 800 }}>
                    <div>CODIGO</div>
                    <div>NOMBRE</div>
                    <div>ESTADO</div>
                    <div />
                </div>
                {depositos.length === 0 ? (
                    <div style={{ padding: 50, textAlign: 'center', color: '#6B6B7E', fontSize: 13 }}>
                        Sin depositos cargados.
                    </div>
                ) : depositos.map(dep => (
                    <div key={dep.id} style={{ display: 'grid', gridTemplateColumns: '120px minmax(220px, 1fr) 100px 90px', gap: 10, alignItems: 'center', padding: '14px 24px', borderBottom: '1px solid #E0DED8', backgroundColor: editing?.id === dep.id ? '#F3EEE0' : '#FAFAF7' }}>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 900, color: '#2E2E7F' }}>{dep.codigo || '-'}</div>
                        <div style={{ fontSize: 13, color: '#1A1A40', overflowWrap: 'anywhere' }}>{dep.nombre || '-'}</div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 900, color: dep.activo === false ? '#991B1B' : '#047857' }}>
                            {dep.activo === false ? 'INACTIVO' : 'ACTIVO'}
                        </div>
                        <button
                            onClick={() => startEdit(dep)}
                            style={{ border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', color: '#2E2E7F', padding: '7px 8px', cursor: 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 900 }}
                        >
                            EDITAR
                        </button>
                    </div>
                ))}
            </div>

            <aside style={{ borderLeft: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', overflow: 'auto' }}>
                <form onSubmit={submit} style={{ padding: 18 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'flex-start', marginBottom: 14 }}>
                        <div>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.18em', fontWeight: 700 }}>
                                {editing ? 'EDITAR' : 'NUEVO'}
                            </div>
                            <h3 style={{ margin: '4px 0 0', fontSize: 18, color: '#2E2E7F' }}>Deposito</h3>
                        </div>
                        <button
                            type="button"
                            onClick={onRefresh}
                            title="Actualizar"
                            style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', color: '#2E2E7F', cursor: 'pointer', padding: 7 }}
                        >
                            <RefreshCw size={14} strokeWidth={2.5} />
                        </button>
                    </div>
                    <label style={labelStyle}>NOMBRE</label>
                    <input
                        value={nombre}
                        onChange={(e) => setNombre(e.target.value)}
                        disabled={submitting}
                        style={{ width: '100%', boxSizing: 'border-box', border: '1.5px solid #2E2E7F', padding: 10, marginBottom: 12, fontSize: 13 }}
                    />
                    <label style={labelStyle}>CODIGO</label>
                    <input
                        value={codigo}
                        onChange={(e) => setCodigo(e.target.value.toUpperCase())}
                        disabled={submitting}
                        style={{ width: '100%', boxSizing: 'border-box', border: '1.5px solid #2E2E7F', padding: 10, marginBottom: 12, fontFamily: '"JetBrains Mono", monospace', fontSize: 13, fontWeight: 800 }}
                    />
                    {editing && (
                        <label style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12, fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 800, color: '#2E2E7F' }}>
                            <input
                                type="checkbox"
                                checked={activo}
                                onChange={(e) => setActivo(e.target.checked)}
                                disabled={submitting}
                                style={{ width: 16, height: 16, accentColor: '#2E2E7F' }}
                            />
                            ACTIVO
                        </label>
                    )}
                    {error && <FormNotice tone="error" text={error} />}
                    {ok && <FormNotice tone="ok" text={ok} />}
                    <button
                        type="submit"
                        disabled={submitting}
                        style={{ marginTop: 10, width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: submitting ? '#6B6B7E' : '#2E2E7F', color: '#FFFFFF', padding: '10px 12px', cursor: submitting ? 'wait' : 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 900, letterSpacing: '0.08em' }}
                    >
                        {submitting ? 'GUARDANDO...' : 'GUARDAR'}
                    </button>
                    {editing && (
                        <button
                            type="button"
                            onClick={resetForm}
                            disabled={submitting}
                            style={{ marginTop: 8, width: '100%', border: '1.5px solid #A3A3B5', backgroundColor: '#FFFFFF', color: '#2E2E7F', padding: '9px 12px', cursor: 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 900 }}
                        >
                            CANCELAR
                        </button>
                    )}
                </form>
            </aside>
        </div>
    );
}

function TransferenciasAdminPanel({ depositos, selected, depositoSeleccionado, onTransfer }) {
    const [codigo, setCodigo] = useState(selected?.codigo_externo || '');
    const [origen, setOrigen] = useState(depositoSeleccionado !== '0' ? depositoSeleccionado : '');
    const [destino, setDestino] = useState('');
    const [cantidad, setCantidad] = useState('');
    const [motivo, setMotivo] = useState('');
    const [submitting, setSubmitting] = useState(false);
    const [historial, setHistorial] = useState([]);
    const [loadingHistorial, setLoadingHistorial] = useState(false);
    const [errorHistorial, setErrorHistorial] = useState('');
    const [error, setError] = useState('');
    const [ok, setOk] = useState('');
    const labelStyle = {
        display: 'block',
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 10,
        letterSpacing: '0.08em',
        fontWeight: 800,
        color: '#6B6B7E',
        marginBottom: 5,
    };

    useEffect(() => {
        if (selected?.codigo_externo) setCodigo(selected.codigo_externo);
    }, [selected?.codigo_externo]);

    useEffect(() => {
        if (depositoSeleccionado !== '0') setOrigen(depositoSeleccionado);
    }, [depositoSeleccionado]);

    const cargarHistorial = () => {
        setLoadingHistorial(true);
        setErrorHistorial('');
        return apiCall('/api/admin/stock/transferencias?limit=50')
            .then(data => setHistorial(Array.isArray(data.items) ? data.items : []))
            .catch(err => setErrorHistorial(err.message || 'No se pudo cargar el historial.'))
            .finally(() => setLoadingHistorial(false));
    };

    useEffect(() => {
        cargarHistorial();
    }, []);

    const submit = async (e) => {
        e.preventDefault();
        setError('');
        setOk('');
        const codigoTrim = codigo.trim();
        const cantidadNum = Number(cantidad);
        if (!codigoTrim) {
            setError('Selecciona o ingresa un producto.');
            return;
        }
        if (!origen || !destino) {
            setError('Elegi deposito origen y destino.');
            return;
        }
        if (origen === destino) {
            setError('El origen y el destino no pueden ser iguales.');
            return;
        }
        if (!Number.isInteger(cantidadNum) || cantidadNum <= 0) {
            setError('La cantidad debe ser un entero positivo.');
            return;
        }
        if (!motivo.trim()) {
            setError('El motivo es obligatorio.');
            return;
        }
        setSubmitting(true);
        try {
            await onTransfer({
                codigo_externo: codigoTrim,
                deposito_origen_id: Number(origen),
                deposito_destino_id: Number(destino),
                cantidad: cantidadNum,
                motivo: motivo.trim(),
            });
            setCantidad('');
            setMotivo('');
            setOk('Transferencia registrada.');
            await cargarHistorial();
        } catch (err) {
            setError(err.message || 'No se pudo registrar la transferencia.');
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div style={{ flex: 1, overflow: 'auto', padding: 24 }}>
            <form onSubmit={submit} style={{ maxWidth: 720, backgroundColor: '#FFFFFF', border: '1.5px solid #2E2E7F', padding: 18 }}>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.18em', fontWeight: 700 }}>
                    TRANSFERENCIA
                </div>
                <h3 style={{ margin: '4px 0 14px', fontSize: 18, color: '#2E2E7F' }}>Movimiento entre depositos</h3>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                    <div>
                        <label style={labelStyle}>PRODUCTO</label>
                        <input
                            value={codigo}
                            onChange={(e) => setCodigo(e.target.value)}
                            disabled={submitting}
                            placeholder="Codigo externo"
                            style={{ width: '100%', boxSizing: 'border-box', border: '1.5px solid #2E2E7F', padding: 10, fontFamily: '"JetBrains Mono", monospace', fontSize: 13, fontWeight: 800 }}
                        />
                    </div>
                    <div>
                        <label style={labelStyle}>CANTIDAD</label>
                        <input
                            type="number"
                            min="1"
                            step="1"
                            value={cantidad}
                            onChange={(e) => setCantidad(e.target.value)}
                            disabled={submitting}
                            style={{ width: '100%', boxSizing: 'border-box', border: '1.5px solid #2E2E7F', padding: 10, fontFamily: '"JetBrains Mono", monospace', fontSize: 13, fontWeight: 800 }}
                        />
                    </div>
                    <div>
                        <label style={labelStyle}>ORIGEN</label>
                        <select
                            value={origen}
                            onChange={(e) => setOrigen(e.target.value)}
                            disabled={submitting}
                            style={{ width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: 10, fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 800 }}
                        >
                            <option value="">Elegir origen</option>
                            {depositos.map(dep => <option key={dep.id} value={String(dep.id)}>{dep.codigo || dep.nombre}</option>)}
                        </select>
                    </div>
                    <div>
                        <label style={labelStyle}>DESTINO</label>
                        <select
                            value={destino}
                            onChange={(e) => setDestino(e.target.value)}
                            disabled={submitting}
                            style={{ width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: 10, fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 800 }}
                        >
                            <option value="">Elegir destino</option>
                            {depositos.map(dep => <option key={dep.id} value={String(dep.id)}>{dep.codigo || dep.nombre}</option>)}
                        </select>
                    </div>
                </div>
                <label style={{ ...labelStyle, marginTop: 12 }}>MOTIVO</label>
                <textarea
                    value={motivo}
                    onChange={(e) => setMotivo(e.target.value)}
                    disabled={submitting}
                    rows={3}
                    style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', minHeight: 76, border: '1.5px solid #2E2E7F', padding: 10, fontSize: 13, lineHeight: 1.35 }}
                />
                {selected && (
                    <div style={{ marginTop: 10, padding: 10, border: '1px solid #E0DED8', backgroundColor: '#FAFAF7', fontSize: 12, color: '#1A1A40', lineHeight: 1.4 }}>
                        Seleccionado: <b>{selected.codigo_externo}</b> - disponible visible {Number(selected.stock_disponible || 0).toLocaleString('es-AR')}
                    </div>
                )}
                {error && <FormNotice tone="error" text={error} />}
                {ok && <FormNotice tone="ok" text={ok} />}
                <button
                    type="submit"
                    disabled={submitting}
                    style={{ marginTop: 12, border: '1.5px solid #2E2E7F', backgroundColor: submitting ? '#6B6B7E' : '#2E2E7F', color: '#FFFFFF', padding: '10px 14px', cursor: submitting ? 'wait' : 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 900, letterSpacing: '0.08em', display: 'inline-flex', alignItems: 'center', gap: 8 }}
                >
                    <ArrowRight size={14} strokeWidth={3} />
                    {submitting ? 'TRANSFIRIENDO...' : 'TRANSFERIR'}
                </button>
            </form>
            <div style={{ marginTop: 18, maxWidth: 920, backgroundColor: '#FFFFFF', border: '1.5px solid #2E2E7F' }}>
                <div style={{ padding: '14px 16px', borderBottom: '1px solid #E0DED8', display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
                    <div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.18em', fontWeight: 700 }}>
                            HISTORIAL
                        </div>
                        <h3 style={{ margin: '3px 0 0', fontSize: 16, color: '#2E2E7F' }}>Ultimas transferencias</h3>
                    </div>
                    <button
                        type="button"
                        onClick={cargarHistorial}
                        disabled={loadingHistorial}
                        title="Actualizar historial"
                        style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', color: '#2E2E7F', cursor: loadingHistorial ? 'wait' : 'pointer', padding: '7px 9px', display: 'flex', alignItems: 'center', gap: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 900 }}
                    >
                        <RefreshCw size={13} strokeWidth={2.5} />
                        REFRESH
                    </button>
                </div>
                {errorHistorial ? (
                    <div style={{ margin: 16, padding: 10, border: '1px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 12 }}>
                        {errorHistorial}
                    </div>
                ) : loadingHistorial ? (
                    <div style={{ padding: 28, textAlign: 'center', color: '#6B6B7E', fontFamily: '"JetBrains Mono", monospace', fontSize: 11 }}>
                        CARGANDO HISTORIAL...
                    </div>
                ) : historial.length === 0 ? (
                    <div style={{ padding: 28, textAlign: 'center', color: '#6B6B7E', fontSize: 13 }}>
                        Sin transferencias registradas.
                    </div>
                ) : (
                    <div>
                        <div style={{ display: 'grid', gridTemplateColumns: '120px minmax(140px, 1fr) 96px 96px 74px minmax(160px, 1fr)', gap: 10, padding: '9px 16px', borderBottom: '1px solid #E0DED8', backgroundColor: '#FAFAF7', fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#6B6B7E', letterSpacing: '0.08em', fontWeight: 900 }}>
                            <div>FECHA</div>
                            <div>PRODUCTO</div>
                            <div>ORIGEN</div>
                            <div>DESTINO</div>
                            <div style={{ textAlign: 'right' }}>CANT.</div>
                            <div>MOTIVO</div>
                        </div>
                        {historial.map(row => (
                            <div key={row.id} style={{ display: 'grid', gridTemplateColumns: '120px minmax(140px, 1fr) 96px 96px 74px minmax(160px, 1fr)', gap: 10, padding: '12px 16px', borderBottom: '1px solid #E0DED8', alignItems: 'center' }}>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E' }}>{formatPedidoDate(row.fecha)}</div>
                                <div style={{ minWidth: 0 }}>
                                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 900, color: '#2E2E7F' }}>{row.codigo_externo || '-'}</div>
                                    <div style={{ fontSize: 11, color: '#6B6B7E', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{row.descripcion || '-'}</div>
                                </div>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 800, color: '#1A1A40', overflowWrap: 'anywhere' }}>{row.deposito_origen_codigo || '-'}</div>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 800, color: '#1A1A40', overflowWrap: 'anywhere' }}>{row.deposito_destino_codigo || '-'}</div>
                                <div style={{ textAlign: 'right', fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 900, color: '#1A1A40' }}>{Number(row.cantidad || 0).toLocaleString('es-AR')}</div>
                                <div style={{ fontSize: 12, color: '#1A1A40', lineHeight: 1.3 }}>
                                    {row.motivo || '-'}
                                    <div style={{ marginTop: 3, fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#6B6B7E' }}>{row.usuario || '-'}</div>
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}

function FormNotice({ tone, text }) {
    const isError = tone === 'error';
    return (
        <div style={{ marginTop: 8, padding: 9, border: `1px solid ${isError ? '#DC2626' : '#059669'}`, backgroundColor: isError ? '#FEF2F2' : '#ECFDF5', color: isError ? '#991B1B' : '#047857', fontSize: 12, lineHeight: 1.35 }}>
            {text}
        </div>
    );
}

function StockNumber({ value, color }) {
    return (
        <div style={{ textAlign: 'right', fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 800, color }}>
            {Number(value || 0).toLocaleString('es-AR')}
        </div>
    );
}

function StockMovimientosPanel({ item, movimientos, loading, error, onCreateMovimiento, onEditProducto, onClose, readOnlyAjustes = false, depositoLabel = '' }) {
    const [tipo, setTipo] = useState('ENTRADA');
    const [cantidad, setCantidad] = useState('');
    const [motivo, setMotivo] = useState('');
    const [motivoNuevo, setMotivoNuevo] = useState('');
    const [submitting, setSubmitting] = useState(false);
    const [formError, setFormError] = useState('');
    const [formOk, setFormOk] = useState('');

    useEffect(() => {
        setTipo('ENTRADA');
        setCantidad('');
        setMotivo('');
        setMotivoNuevo('');
        setFormError('');
        setFormOk('');
        setSubmitting(false);
    }, [item.codigo_externo]);

    const submitMovimiento = async (e) => {
        e.preventDefault();
        setFormError('');
        setFormOk('');

        if (readOnlyAjustes) {
            setFormError('Elegí un depósito concreto para registrar movimientos.');
            return;
        }

        const cantidadNum = Number(cantidad);
        if (!Number.isInteger(cantidadNum) || cantidadNum <= 0) {
            setFormError('La cantidad debe ser un entero positivo.');
            return;
        }

        const motivoTrim = (motivo === '__NEW__' ? motivoNuevo : motivo).trim();
        if (!motivoTrim) {
            setFormError('El motivo es obligatorio.');
            return;
        }

        setSubmitting(true);
        try {
            await onCreateMovimiento({
                tipo_movimiento: tipo,
                cantidad: cantidadNum,
                motivo: motivoTrim,
            });
            setCantidad('');
            setMotivo('');
            setMotivoNuevo('');
            setFormOk('Movimiento registrado.');
        } catch (err) {
            setFormError(err.message || 'No se pudo registrar el movimiento.');
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <aside style={{ borderLeft: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', minWidth: 0, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
            <div style={{ padding: 18, borderBottom: '1px solid #E0DED8', display: 'flex', justifyContent: 'space-between', gap: 12 }}>
                <div style={{ minWidth: 0 }}>
                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.18em', fontWeight: 700 }}>
                        MOVIMIENTOS
                    </div>
                    <h3 style={{ margin: '4px 0', fontSize: 18, color: '#2E2E7F', overflowWrap: 'anywhere' }}>{item.codigo_externo}</h3>
                    <div style={{ fontSize: 12, color: '#6B6B7E', lineHeight: 1.35 }}>{item.descripcion || '-'}</div>
                    {depositoLabel && (
                        <div style={{ marginTop: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', letterSpacing: '0.08em' }}>
                            {depositoLabel}
                        </div>
                    )}
                </div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'flex-start' }}>
                    <button
                        onClick={onEditProducto}
                        style={{ background: '#FFFFFF', border: '1.5px solid #2E2E7F', color: '#2E2E7F', cursor: 'pointer', padding: '6px 8px', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 800 }}
                    >
                        EDITAR
                    </button>
                    <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 2 }}>
                        <X size={18} strokeWidth={2.5} />
                    </button>
                </div>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, padding: 18, borderBottom: '1px solid #E0DED8', backgroundColor: '#F3EEE0' }}>
                <StockMetric label="TOTAL" value={item.stock_total} color="#1A1A40" />
                <StockMetric label="RESERVADO" value={item.stock_reservado} color="#D97706" />
                <StockMetric label="DISPONIBLE" value={item.stock_disponible} color="#059669" />
            </div>
            <form onSubmit={submitMovimiento} style={{ padding: 18, borderBottom: '1px solid #E0DED8', backgroundColor: '#FAFAF7' }}>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#2E2E7F', letterSpacing: '0.12em', fontWeight: 800, marginBottom: 10 }}>
                    AJUSTE ADMIN
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 96px', gap: 8, marginBottom: 8 }}>
                    <select
                        value={tipo}
                        onChange={(e) => setTipo(e.target.value)}
                        disabled={submitting || readOnlyAjustes}
                        style={{ width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: '9px 8px', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 800, color: '#1A1A40', outline: 'none' }}
                    >
                        <option value="ENTRADA">ENTRADA</option>
                        <option value="AJUSTE_POSITIVO">AJUSTE +</option>
                        <option value="AJUSTE_NEGATIVO">AJUSTE -</option>
                    </select>
                    <input
                        type="number"
                        min="1"
                        step="1"
                        value={cantidad}
                        onChange={(e) => setCantidad(e.target.value)}
                        disabled={submitting || readOnlyAjustes}
                        placeholder="Cant."
                        style={{ width: '100%', boxSizing: 'border-box', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: '9px 8px', fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 800, color: '#1A1A40', outline: 'none' }}
                    />
                </div>
                <select
                    value={motivo}
                    onChange={(e) => setMotivo(e.target.value)}
                    disabled={submitting || readOnlyAjustes}
                    style={{ width: '100%', boxSizing: 'border-box', border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: 9, fontSize: 12, color: '#1A1A40', outline: 'none' }}
                >
                    <option value="">Motivo obligatorio</option>
                    {MOTIVOS_STOCK_DEFAULT.map(opt => <option key={opt} value={opt}>{opt}</option>)}
                    <option value="__NEW__">Nuevo...</option>
                </select>
                {motivo === '__NEW__' && (
                    <textarea
                        value={motivoNuevo}
                        onChange={(e) => setMotivoNuevo(e.target.value)}
                        disabled={submitting || readOnlyAjustes}
                        rows={2}
                        placeholder="Nuevo motivo"
                        style={{ width: '100%', boxSizing: 'border-box', resize: 'vertical', minHeight: 58, border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', padding: 9, fontSize: 12, color: '#1A1A40', outline: 'none', lineHeight: 1.35, marginTop: 6 }}
                    />
                )}
                {formError && (
                    <div style={{ marginTop: 8, padding: 9, border: '1px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 12, lineHeight: 1.35 }}>
                        {formError}
                    </div>
                )}
                {formOk && (
                    <div style={{ marginTop: 8, padding: 9, border: '1px solid #059669', backgroundColor: '#ECFDF5', color: '#047857', fontSize: 12, lineHeight: 1.35 }}>
                        {formOk}
                    </div>
                )}
                <button
                    type="submit"
                    disabled={submitting || readOnlyAjustes}
                    style={{ marginTop: 10, width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: (submitting || readOnlyAjustes) ? '#6B6B7E' : '#2E2E7F', color: '#FFFFFF', padding: '10px 12px', cursor: submitting ? 'wait' : (readOnlyAjustes ? 'not-allowed' : 'pointer'), fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 900, letterSpacing: '0.08em', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7 }}
                >
                    <Check size={14} strokeWidth={3} />
                    {readOnlyAjustes ? 'ELEGIR DEPÓSITO' : (submitting ? 'REGISTRANDO...' : 'REGISTRAR')}
                </button>
            </form>
            <div style={{ flex: 1, overflow: 'auto' }}>
                {error ? (
                    <div style={{ margin: 18, padding: 12, border: '1.5px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 12 }}>
                        {error}
                    </div>
                ) : loading ? (
                    <div style={{ padding: 34, textAlign: 'center', color: '#6B6B7E', fontFamily: '"JetBrains Mono", monospace', fontSize: 11 }}>
                        CARGANDO...
                    </div>
                ) : movimientos.length === 0 ? (
                    <div style={{ padding: 34, textAlign: 'center', color: '#6B6B7E', fontSize: 13, lineHeight: 1.45 }}>
                        Sin movimientos registrados para este producto.
                    </div>
                ) : (
                    movimientos.map(mov => (
                        <div key={mov.id} style={{ padding: '14px 18px', borderBottom: '1px solid #E0DED8' }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, marginBottom: 6 }}>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 800, color: '#2E2E7F' }}>{mov.tipo_movimiento}</div>
                                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 800, color: '#1A1A40' }}>{Number(mov.cantidad || 0).toLocaleString('es-AR')}</div>
                            </div>
                            <div style={{ fontSize: 12, color: '#1A1A40', lineHeight: 1.35 }}>{mov.motivo || '-'}</div>
                            <div style={{ marginTop: 6, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E' }}>
                                {formatPedidoDate(mov.fecha)} · {mov.deposito_codigo || mov.deposito_nombre || '-'} · {mov.usuario || '-'}
                            </div>
                        </div>
                    ))
                )}
            </div>
        </aside>
    );
}

function ProductoAdminFormPanel({ mode, item, opciones, onSuggestCodigo, onSave, onClose, depositoLabel = '' }) {
    const isCreate = mode === 'create';
    const [codigo, setCodigo] = useState(item?.codigo_externo || '');
    const [skuInterno, setSkuInterno] = useState(item?.sku_interno || '');
    const [sulgArticuloId, setSulgArticuloId] = useState(item?.sulg_articulo_id ? String(item.sulg_articulo_id) : '');
    const [descripcion, setDescripcion] = useState(item?.descripcion || '');
    const [marca, setMarca] = useState(item?.marca || '');
    const [marcaNueva, setMarcaNueva] = useState('');
    const [tipo, setTipo] = useState(item?.tipo || '');
    const [tipoNuevo, setTipoNuevo] = useState('');
    const [categoria, setCategoria] = useState(item?.categoria || '');
    const [categoriaNueva, setCategoriaNueva] = useState('');
    const [rubro, setRubro] = useState(item?.rubro || '');
    const [rubroNuevo, setRubroNuevo] = useState('');
    const [subrubro, setSubrubro] = useState(item?.subrubro || '');
    const [subrubroNuevo, setSubrubroNuevo] = useState('');
    const [medidas, setMedidas] = useState(item?.medidas || '');
    const [canal, setCanal] = useState(item?.canal || '');
    const [canalNuevo, setCanalNuevo] = useState('');
    const [unidad, setUnidad] = useState(item?.unidad || 'Unidades');
    const [unidadNueva, setUnidadNueva] = useState('');
    const [estadoProducto, setEstadoProducto] = useState(item?.estado_producto || (isCreate ? 'BORRADOR' : 'ACTIVO'));
    const [origenCodigo, setOrigenCodigo] = useState(item?.origen_codigo === 'PROVEEDOR_SULG' ? 'PROVEEDOR_PEDEVE' : (item?.origen_codigo || 'PROVEEDOR_PEDEVE'));
    const [fotoUrl, setFotoUrl] = useState(item?.foto_url || '');
    const [stockInicial, setStockInicial] = useState('');
    const [motivo, setMotivo] = useState('');
    const [motivoNuevo, setMotivoNuevo] = useState('');
    const [submitting, setSubmitting] = useState(false);
    const [suggesting, setSuggesting] = useState(false);
    const [error, setError] = useState('');
    const fotoInputRef = useRef(null);

    useEffect(() => {
        setCodigo(item?.codigo_externo || '');
        setSkuInterno(item?.sku_interno || '');
        setSulgArticuloId(item?.sulg_articulo_id ? String(item.sulg_articulo_id) : '');
        setDescripcion(item?.descripcion || '');
        setMarca(item?.marca || '');
        setMarcaNueva('');
        setTipo(item?.tipo || '');
        setTipoNuevo('');
        setCategoria(item?.categoria || '');
        setCategoriaNueva('');
        setRubro(item?.rubro || '');
        setRubroNuevo('');
        setSubrubro(item?.subrubro || '');
        setSubrubroNuevo('');
        setMedidas(item?.medidas || '');
        setCanal(item?.canal || '');
        setCanalNuevo('');
        setUnidad(item?.unidad || 'Unidades');
        setUnidadNueva('');
        setEstadoProducto(item?.estado_producto || (mode === 'create' ? 'BORRADOR' : 'ACTIVO'));
        setOrigenCodigo(item?.origen_codigo === 'PROVEEDOR_SULG' ? 'PROVEEDOR_PEDEVE' : (item?.origen_codigo || 'PROVEEDOR_PEDEVE'));
        setFotoUrl(item?.foto_url || '');
        setStockInicial('');
        setMotivo('');
        setMotivoNuevo('');
        setError('');
        setSubmitting(false);
        setSuggesting(false);
    }, [mode, item?.codigo_externo]);

    const resolvedMarca = marca === '__NEW__' ? marcaNueva.trim() : marca.trim();
    const resolvedTipo = tipo === '__NEW__' ? tipoNuevo.trim() : tipo.trim();
    const resolvedCategoria = categoria === '__NEW__' ? categoriaNueva.trim() : categoria.trim();
    const resolvedRubro = rubro === '__NEW__' ? rubroNuevo.trim() : rubro.trim();
    const resolvedSubrubro = subrubro === '__NEW__' ? subrubroNuevo.trim() : subrubro.trim();
    const resolvedCanal = canal === '__NEW__' ? canalNuevo.trim() : canal.trim();
    const resolvedUnidad = unidad === '__NEW__' ? unidadNueva.trim() : unidad.trim();
    const resolvedMotivo = motivo === '__NEW__' ? motivoNuevo.trim() : motivo.trim();

    const sugerirCodigo = async () => {
        setError('');
        setSuggesting(true);
        try {
            const data = await onSuggestCodigo({ marca: resolvedMarca, tipo: resolvedTipo, origenCodigo });
            if (data.codigo_sugerido) setCodigo(data.codigo_sugerido);
        } catch (err) {
            setError(err.message || 'No se pudo sugerir un código.');
        } finally {
            setSuggesting(false);
        }
    };

    const submit = async (e) => {
        e.preventDefault();
        setError('');

        const codigoTrim = codigo.trim();
        const skuInternoTrim = skuInterno.trim();
        const sulgArticuloIdTrim = sulgArticuloId.trim();
        const descripcionTrim = descripcion.trim();
        const motivoTrim = resolvedMotivo;

        if (isCreate && !codigoTrim) {
            setError('El código es obligatorio.');
            return;
        }
        if (!descripcionTrim) {
            setError('La descripción es obligatoria.');
            return;
        }
        if (!motivoTrim) {
            setError('El motivo es obligatorio.');
            return;
        }

        const stockInicialNum = stockInicial === '' ? 0 : Number(stockInicial);
        if (isCreate && (!Number.isInteger(stockInicialNum) || stockInicialNum < 0)) {
            setError('El stock inicial debe ser cero o un entero positivo.');
            return;
        }
        const sulgArticuloIdNum = sulgArticuloIdTrim === '' ? null : Number(sulgArticuloIdTrim);
        if (sulgArticuloIdNum !== null && (!Number.isInteger(sulgArticuloIdNum) || sulgArticuloIdNum <= 0)) {
            setError('El ID articulo PEDEVE debe ser un entero positivo.');
            return;
        }

        const payload = {
            sku_interno: skuInternoTrim,
            sulg_articulo_id: sulgArticuloIdNum,
            descripcion: descripcionTrim,
            marca: resolvedMarca,
            tipo: resolvedTipo,
            categoria: resolvedCategoria,
            rubro: resolvedRubro,
            subrubro: resolvedSubrubro,
            medidas: medidas.trim(),
            canal: resolvedCanal,
            unidad: resolvedUnidad || 'Unidades',
            activo: estadoProducto === 'ACTIVO',
            estado_producto: estadoProducto,
            origen_codigo: origenCodigo,
            foto_url: fotoUrl.trim(),
            foto_ext: item?.foto_ext || '',
            motivo: motivoTrim,
        };
        if (isCreate) {
            payload.codigo_externo = codigoTrim;
            payload.stock_inicial = stockInicialNum;
        }

        setSubmitting(true);
        try {
            await onSave(payload, mode, item?.codigo_externo || codigoTrim);
        } catch (err) {
            setError(err.message || 'No se pudo guardar el producto.');
        } finally {
            setSubmitting(false);
        }
    };

    const inputStyle = {
        width: '100%',
        boxSizing: 'border-box',
        border: '1.5px solid #2E2E7F',
        backgroundColor: '#FFFFFF',
        padding: '9px 10px',
        fontSize: 12,
        color: '#1A1A40',
        outline: 'none',
    };
    const labelStyle = {
        display: 'block',
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 10,
        letterSpacing: '0.08em',
        fontWeight: 800,
        color: '#6B6B7E',
        marginBottom: 5,
    };
    const selectStyle = { ...inputStyle, appearance: 'auto' };
    const seleccionarArchivoFoto = (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        setFotoUrl(`/fotos/${file.name}`);
    };
    const renderOptionSelect = (label, value, setValue, newValue, setNewValue, values) => (
        <div>
            <label style={labelStyle}>{label}</label>
            <select value={value} onChange={(e) => setValue(e.target.value)} disabled={submitting} style={selectStyle}>
                <option value="">Sin definir</option>
                {values.map(opt => <option key={opt} value={opt}>{opt}</option>)}
                <option value="__NEW__">Nueva...</option>
            </select>
            {value === '__NEW__' && (
                <input
                    value={newValue}
                    onChange={(e) => setNewValue(e.target.value)}
                    disabled={submitting}
                    placeholder={`Nueva ${label.toLowerCase()}`}
                    style={{ ...inputStyle, marginTop: 6 }}
                />
            )}
        </div>
    );

    return (
        <aside style={{ borderLeft: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', minWidth: 0, overflow: 'auto', display: 'flex', flexDirection: 'column' }}>
            <div style={{ padding: 18, borderBottom: '1px solid #E0DED8', display: 'flex', justifyContent: 'space-between', gap: 12 }}>
                <div style={{ minWidth: 0 }}>
                    <h3 style={{ margin: '4px 0', fontSize: 18, color: '#2E2E7F' }}>
                        {isCreate ? 'Nuevo producto' : item?.codigo_externo}
                    </h3>
                    <div style={{ fontSize: 12, color: '#6B6B7E', lineHeight: 1.35 }}>
                        {isCreate ? 'Alta de ficha maestra y stock inicial opcional.' : 'Edición de datos maestros. No modifica stock.'}
                    </div>
                    {isCreate && depositoLabel && (
                        <div style={{ marginTop: 8, padding: '8px 10px', border: '1px solid #E0DED8', backgroundColor: '#F3EEE0', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#2E2E7F', fontWeight: 800, letterSpacing: '0.06em' }}>
                            STOCK INICIAL EN: {depositoLabel.toUpperCase()}
                        </div>
                    )}
                </div>
                <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 2, alignSelf: 'flex-start' }}>
                    <X size={18} strokeWidth={2.5} />
                </button>
            </div>
            <form onSubmit={submit} style={{ padding: 18, display: 'grid', gap: 12 }}>
                <div>
                    <label style={labelStyle}>CÓDIGO</label>
                    {isCreate && (
                        <div style={{ marginBottom: 8 }}>
                            <label style={labelStyle}>ORIGEN CÓDIGO</label>
                            <select
                                value={origenCodigo}
                                onChange={(e) => setOrigenCodigo(e.target.value)}
                                disabled={submitting}
                                style={selectStyle}
                            >
                                <option value="PROVEEDOR_PEDEVE">Proveedor / PEDEVE</option>
                                <option value="INTERNO_DREAMCO">Interno Dreamco</option>
                            </select>
                        </div>
                    )}
                    <div style={{ display: 'grid', gridTemplateColumns: isCreate ? '1fr auto' : '1fr', gap: 8 }}>
                        <input
                            value={codigo}
                            onChange={(e) => setCodigo(e.target.value)}
                            disabled={!isCreate || submitting}
                            style={{ ...inputStyle, fontFamily: '"JetBrains Mono", monospace', fontWeight: 800, backgroundColor: !isCreate ? '#F3EEE0' : '#FFFFFF' }}
                        />
                        {isCreate && origenCodigo === 'PROVEEDOR_PEDEVE' && (
                            <button
                                type="button"
                                onClick={sugerirCodigo}
                                disabled={submitting || suggesting}
                                style={{ border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', color: '#2E2E7F', padding: '8px 9px', cursor: suggesting ? 'wait' : 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 800 }}
                            >
                                {suggesting ? '...' : 'SUGERIR'}
                            </button>
                        )}
                    </div>
                </div>
                <div>
                    <label style={labelStyle}>ID ARTICULO PEDEVE</label>
                    <input
                        type="number"
                        min="1"
                        step="1"
                        value={sulgArticuloId}
                        onChange={(e) => setSulgArticuloId(e.target.value)}
                        disabled={submitting}
                        placeholder="Opcional"
                        style={{ ...inputStyle, fontFamily: '"JetBrains Mono", monospace', fontWeight: 800 }}
                    />
                </div>
                <div>
                    <label style={labelStyle}>DESCRIPCIÓN</label>
                    <textarea
                        value={descripcion}
                        onChange={(e) => setDescripcion(e.target.value)}
                        disabled={submitting}
                        rows={3}
                        style={{ ...inputStyle, resize: 'vertical', minHeight: 74, lineHeight: 1.35 }}
                    />
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {renderOptionSelect('MARCA', marca, setMarca, marcaNueva, setMarcaNueva, opciones.marcas || [])}
                    {renderOptionSelect('TIPO', tipo, setTipo, tipoNuevo, setTipoNuevo, opciones.tipos || [])}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {renderOptionSelect('CATEGORIA', categoria, setCategoria, categoriaNueva, setCategoriaNueva, opciones.categorias || [])}
                    {renderOptionSelect('FAMILIA', rubro, setRubro, rubroNuevo, setRubroNuevo, opciones.rubros || [])}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {renderOptionSelect('PROVEEDOR', subrubro, setSubrubro, subrubroNuevo, setSubrubroNuevo, opciones.subrubros || [])}
                    <div>
                        <label style={labelStyle}>MEDIDAS</label>
                        <input
                            value={medidas}
                            onChange={(e) => setMedidas(e.target.value)}
                            disabled={submitting}
                            placeholder="Ej. 100 Cm x 130 Cm x 100 Cm"
                            style={inputStyle}
                        />
                    </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {renderOptionSelect('CANAL', canal, setCanal, canalNuevo, setCanalNuevo, opciones.canales || [])}
                    {renderOptionSelect('UNIDAD DE MEDIDA', unidad, setUnidad, unidadNueva, setUnidadNueva, opciones.unidades || ['Unidades'])}
                </div>
                <div>
                    <div>
                        <label style={labelStyle}>ESTADO</label>
                        <select value={estadoProducto} onChange={(e) => setEstadoProducto(e.target.value)} disabled={submitting} style={selectStyle}>
                            {(opciones.estados || ['BORRADOR', 'ACTIVO', 'INACTIVO']).map(opt => <option key={opt} value={opt}>{opt}</option>)}
                        </select>
                    </div>
                </div>
                <div>
                    <label style={labelStyle}>FOTO URL / ARCHIVO</label>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: 8 }}>
                        <input
                            value={fotoUrl}
                            onChange={(e) => setFotoUrl(e.target.value)}
                            disabled={submitting}
                            placeholder="https://... o /fotos/codigo.jpg"
                            style={inputStyle}
                        />
                        <button
                            type="button"
                            onClick={() => fotoInputRef.current?.click()}
                            disabled={submitting}
                            style={{ border: '1.5px solid #2E2E7F', backgroundColor: '#FFFFFF', color: '#2E2E7F', padding: '8px 9px', cursor: submitting ? 'wait' : 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 800 }}
                        >
                            BUSCAR
                        </button>
                    </div>
                    <input
                        ref={fotoInputRef}
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        onChange={seleccionarArchivoFoto}
                        style={{ display: 'none' }}
                    />
                </div>
                {isCreate && (
                    <div>
                        <label style={labelStyle}>STOCK INICIAL</label>
                        <input
                            type="number"
                            min="0"
                            step="1"
                            value={stockInicial}
                            onChange={(e) => setStockInicial(e.target.value)}
                            disabled={submitting}
                            placeholder="0"
                            style={{ ...inputStyle, fontFamily: '"JetBrains Mono", monospace', fontWeight: 800 }}
                        />
                    </div>
                )}
                <div>
                    <label style={labelStyle}>MOTIVO</label>
                    <select value={motivo} onChange={(e) => setMotivo(e.target.value)} disabled={submitting} style={selectStyle}>
                        <option value="">Motivo obligatorio para auditoria</option>
                        {(opciones.motivos_producto || MOTIVOS_PRODUCTO_DEFAULT).map(opt => <option key={opt} value={opt}>{opt}</option>)}
                        <option value="__NEW__">Nuevo...</option>
                    </select>
                    {motivo === '__NEW__' && (
                        <textarea
                            value={motivoNuevo}
                            onChange={(e) => setMotivoNuevo(e.target.value)}
                            disabled={submitting}
                            rows={3}
                            placeholder="Nuevo motivo"
                            style={{ ...inputStyle, resize: 'vertical', minHeight: 74, lineHeight: 1.35, marginTop: 6 }}
                        />
                    )}
                </div>
                {error && (
                    <div style={{ padding: 10, border: '1px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 12, lineHeight: 1.35 }}>
                        {error}
                    </div>
                )}
                <button
                    type="submit"
                    disabled={submitting}
                    style={{ width: '100%', border: '1.5px solid #2E2E7F', backgroundColor: submitting ? '#6B6B7E' : '#2E2E7F', color: '#FFFFFF', padding: '11px 12px', cursor: submitting ? 'wait' : 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 900, letterSpacing: '0.08em', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7 }}
                >
                    <Check size={14} strokeWidth={3} />
                    {submitting ? 'GUARDANDO...' : 'GUARDAR'}
                </button>
            </form>
        </aside>
    );
}

function StockMetric({ label, value, color }) {
    return (
        <div>
            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', letterSpacing: '0.08em', fontWeight: 800 }}>{label}</div>
            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 14, color, fontWeight: 900, marginTop: 3 }}>{Number(value || 0).toLocaleString('es-AR')}</div>
        </div>
    );
}

function PedidoAdminRow({ pedido, onOpen, puedeDespachar = false, despachando = false, onDespachar }) {
    const estado = (pedido.estado || 'pendiente').toLowerCase();
    const color = estadoColor(estado);
    const fecha = formatPedidoDate(pedido.creado_en || pedido.recibido_en);
    const totalItems = pedido.total_items ?? (pedido.items || []).length;
    const totalUnidades = pedido.total_unidades ?? (pedido.items || []).reduce((s, it) => s + Number(it.qty || 0), 0);

    return (
        <div
            onClick={onOpen}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(); } }}
            style={{
                width: '100%',
                padding: '14px 24px',
                border: 'none',
                borderBottom: '1px solid #E0DED8',
                backgroundColor: '#FAFAF7',
                cursor: 'pointer',
                display: 'grid',
                gridTemplateColumns: 'minmax(120px, 0.9fr) minmax(180px, 1.3fr) minmax(120px, 0.8fr) 92px auto',
                gap: 12,
                alignItems: 'center',
                textAlign: 'left',
            }}
        >
            <div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, fontWeight: 800, color: '#2E2E7F' }}>
                    {pedido.numero_pedido || pedido.pedido_id || '-'}
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', marginTop: 3 }}>
                    {fecha}
                </div>
                {(pedido.deposito_codigo || pedido.deposito_nombre) && (
                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#1A1A40', marginTop: 3, fontWeight: 800, letterSpacing: '0.06em' }}>
                        DEP · {pedido.deposito_codigo || pedido.deposito_nombre}
                    </div>
                )}
            </div>
            <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 700, color: '#1A1A40', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {pedido.cliente || '-'}
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', marginTop: 3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {pedido.solicitante_mail || 'sin solicitante'}
                </div>
            </div>
            <div>
                <EstadoBadge estado={estado} />
                {pedido.editado_de && (
                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#6B6B7E', marginTop: 4 }}>
                        EDITA {pedido.editado_de}
                    </div>
                )}
                {estado === 'editado' && pedido.estado_mensaje && (
                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#6B6B7E', marginTop: 4 }}>
                        {pedido.estado_mensaje}
                    </div>
                )}
            </div>
            <div style={{ textAlign: 'right' }}>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, color: '#1A1A40', fontWeight: 700 }}>
                    {totalItems} items
                </div>
                <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: color }}>
                    {Number(totalUnidades || 0).toLocaleString('es-AR')} u.
                </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                {puedeDespachar && (
                    <button
                        onClick={onDespachar}
                        disabled={despachando}
                        title="Despachar pedido (registra SALIDA)"
                        style={{
                            backgroundColor: '#2E2E7F',
                            color: '#FFFFFF',
                            border: 'none',
                            padding: '8px 12px',
                            fontFamily: '"JetBrains Mono", monospace',
                            fontSize: 10,
                            fontWeight: 800,
                            letterSpacing: '0.08em',
                            cursor: despachando ? 'wait' : 'pointer',
                            opacity: despachando ? 0.6 : 1,
                        }}
                    >
                        {despachando ? 'DESPACHANDO…' : 'DESPACHAR'}
                    </button>
                )}
                <Eye size={16} strokeWidth={2.5} color="#2E2E7F" />
            </div>
        </div>
    );
}

function PedidoDetalleModal({ pedido, puedeDespachar = false, despachando = false, onDespachar, despachoError = '', onClose }) {
    const estado = (pedido.estado || 'pendiente').toLowerCase();
    const items = pedido.items || [];
    const totalUnidades = pedido.total_unidades ?? items.reduce((s, it) => s + Number(it.qty || 0), 0);
    const mensaje = pedido.estado_mensaje || pedido.editado_mensaje || '';

    return createPortal(
        <div
            onClick={onClose}
            style={{
                position: 'fixed', inset: 0,
                backgroundColor: 'rgba(26,26,64,0.55)',
                zIndex: 260,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                padding: 24,
            }}
        >
            <div
                onClick={(e) => e.stopPropagation()}
                style={{
                    width: '100%',
                    maxWidth: 720,
                    maxHeight: '86vh',
                    overflow: 'auto',
                    backgroundColor: '#FFFFFF',
                    border: '2px solid #2E2E7F',
                    boxShadow: '0 20px 60px rgba(26,26,64,0.25)',
                }}
            >
                <div style={{ padding: '20px 24px', borderBottom: '2px solid #2E2E7F', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16 }}>
                    <div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.18em', fontWeight: 700 }}>
                            DETALLE DE PEDIDO
                        </div>
                        <h3 style={{ margin: '4px 0', fontSize: 22, color: '#2E2E7F' }}>{pedido.numero_pedido || pedido.pedido_id}</h3>
                        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                            <EstadoBadge estado={estado} />
                            <span style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#6B6B7E' }}>
                                {formatPedidoDate(pedido.creado_en || pedido.recibido_en)}
                            </span>
                        </div>
                    </div>
                    <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                        <X size={20} strokeWidth={2.5} />
                    </button>
                </div>

                <div style={{ padding: 24, display: 'grid', gap: 18 }}>
                    {puedeDespachar && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, padding: 14, border: '1.5px solid #2E2E7F', backgroundColor: '#F3EEE0' }}>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#2E2E7F', fontWeight: 800, letterSpacing: '0.12em' }}>
                                ACCIÓN DE DESPACHO
                            </div>
                            <div style={{ fontSize: 12, color: '#1A1A40', lineHeight: 1.4 }}>
                                Confirma que el pedido salió físicamente del depósito. Registra una SALIDA por cada item y consume la reserva. No se puede deshacer.
                            </div>
                            <button
                                onClick={onDespachar}
                                disabled={despachando}
                                style={{
                                    alignSelf: 'flex-start',
                                    backgroundColor: '#2E2E7F',
                                    color: '#FFFFFF',
                                    border: 'none',
                                    padding: '12px 20px',
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontSize: 12,
                                    fontWeight: 800,
                                    letterSpacing: '0.1em',
                                    cursor: despachando ? 'wait' : 'pointer',
                                    opacity: despachando ? 0.6 : 1,
                                }}
                            >
                                {despachando ? 'DESPACHANDO…' : 'DESPACHAR PEDIDO'}
                            </button>
                            {despachoError && (
                                <div style={{ marginTop: 6, padding: 10, border: '1.5px solid #DC2626', backgroundColor: '#FEF2F2', color: '#991B1B', fontSize: 12, lineHeight: 1.4 }}>
                                    {despachoError}
                                </div>
                            )}
                        </div>
                    )}
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 14 }}>
                        <PedidoInfo label="PDV / DESTINATARIO" value={pedido.cliente || '-'} />
                        <PedidoInfo label="DEPÓSITO DE ORIGEN" value={pedido.deposito_nombre || pedido.deposito_codigo || `Depósito ${pedido.deposito_id || 1}`} />
                        <PedidoInfo label="SOLICITANTE" value={pedido.solicitante_mail || '-'} />
                        <PedidoInfo label="CONTACTO" value={`${pedido.contacto_nombre || '-'} · ${pedido.contacto_tel || '-'}`} />
                        <PedidoInfo label="ENTREGA" value={`${pedido.dias_entrega || '-'} · ${pedido.franja_desde || '?'} a ${pedido.franja_hasta || '?'}`} />
                    </div>

                    <PedidoInfo label="DIRECCION" value={pedido.direccion || '-'} />

                    {(pedido.editado_de || mensaje) && (
                        <div style={{ padding: 12, backgroundColor: '#F3EEE0', borderLeft: `4px solid ${estadoColor(estado)}`, fontSize: 13, color: '#1A1A40', lineHeight: 1.45 }}>
                            {pedido.editado_de && <div><b>Edita pedido original:</b> {pedido.editado_de}</div>}
                            {mensaje && <div><b>Mensaje:</b> {mensaje}</div>}
                        </div>
                    )}

                    {pedido.notas && <PedidoInfo label="OBSERVACIONES" value={pedido.notas} />}

                    <div>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#E85050', letterSpacing: '0.14em', fontWeight: 700 }}>
                                ITEMS
                            </div>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#2E2E7F', fontWeight: 700 }}>
                                {items.length} items · {Number(totalUnidades || 0).toLocaleString('es-AR')} u.
                            </div>
                        </div>
                        <div style={{ border: '1px solid #E0DED8' }}>
                            {items.map((it, idx) => (
                                <div key={`${it.c}-${idx}`} style={{ display: 'grid', gridTemplateColumns: '90px 1fr 64px', gap: 12, padding: '10px 12px', borderBottom: idx < items.length - 1 ? '1px solid #E0DED8' : 'none', alignItems: 'center' }}>
                                    <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 12, color: '#2E2E7F', fontWeight: 800 }}>{it.c}</div>
                                    <div style={{ minWidth: 0 }}>
                                        <div style={{ fontSize: 13, color: '#1A1A40', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{it.d || '-'}</div>
                                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E' }}>{it.m || 'Sin marca'} · {it.t || 'Sin tipo'}</div>
                                    </div>
                                    <div style={{ textAlign: 'right', fontFamily: '"JetBrains Mono", monospace', fontSize: 13, color: '#E85050', fontWeight: 800 }}>x{it.qty}</div>
                                </div>
                            ))}
                        </div>
                    </div>
                </div>
            </div>
        </div>,
        document.body
    );
}

function PedidoInfo({ label, value }) {
    return (
        <div>
            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#6B6B7E', letterSpacing: '0.12em', fontWeight: 700, marginBottom: 4 }}>{label}</div>
            <div style={{ fontSize: 13, color: '#1A1A40', lineHeight: 1.45, whiteSpace: 'pre-wrap' }}>{value}</div>
        </div>
    );
}

function EstadoBadge({ estado }) {
    const e = (estado || 'pendiente').toLowerCase();
    const color = estadoColor(e);
    return (
        <span style={{
            display: 'inline-flex',
            alignItems: 'center',
            padding: '3px 8px',
            backgroundColor: color,
            color: '#FFFFFF',
            fontFamily: '"JetBrains Mono", monospace',
            fontSize: 10,
            fontWeight: 800,
            letterSpacing: '0.08em',
        }}>
            {e.toUpperCase()}
        </span>
    );
}

function estadoColor(estado) {
    return {
        pendiente: '#D97706',
        aprobado: '#059669',
        rechazado: '#DC2626',
        editado: '#2E2E7F',
        despachado: '#1A1A40',
    }[(estado || 'pendiente').toLowerCase()] || '#6B6B7E';
}

function formatPedidoDate(value) {
    if (!value) return '-';
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return '-';
    return d.toLocaleString('es-AR', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' });
}

// ==================== FOOTER ====================
// Pie de pagina con 4 secciones: identidad del sistema, enlaces rapidos,
// contacto interno y linea legal con referencias a ley argentina.
function AppFooter({ usuario, tieneNovedades, onOpenCarrito, onOpenNovedades, onOpenPedidos, onOpenStock, onOpenPolicy, onOpenManual, onLogout }) {
    const C_AZUL = '#2E2E7F';
    const C_ROJO = '#E85050';
    const C_TXT = '#1A1A40';
    const C_MUTED = '#6B6B7E';
    const C_BORDE = '#E0DED8';

    const colTitle = {
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 10, letterSpacing: '0.2em', color: C_ROJO,
        textTransform: 'uppercase', fontWeight: 700,
        marginBottom: 12,
    };
    const link = {
        display: 'block', padding: '4px 0',
        color: C_TXT, fontSize: 13, textDecoration: 'none',
        cursor: 'pointer', background: 'transparent', border: 'none',
        textAlign: 'left', fontFamily: 'inherit',
    };

    const anio = new Date().getFullYear();

    return (
        <footer style={{
            borderTop: `3px solid ${C_AZUL}`,
            marginTop: 48, backgroundColor: '#FAFAF7', color: C_TXT,
        }}>
            <div style={{ maxWidth: 1400, margin: '0 auto', padding: '32px 32px 16px' }}>
                <div style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                    gap: 32,
                }}>
                    {/* Columna 1: identidad */}
                    <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                            <img src="/LOGO_DREAMCO.png" alt="Dreamco" width={32} height={32}
                                 style={{ display: 'block', objectFit: 'contain' }} />
                            <span style={{ fontSize: 15, fontWeight: 700, color: C_AZUL, letterSpacing: '-0.01em' }}>
                                Dreamco POP
                            </span>
                        </div>
                        <p style={{ fontSize: 12, color: C_MUTED, lineHeight: 1.5, margin: 0 }}>
                            Sistema interno de gestión de material POP.
                        </p>
                        <div style={{
                            marginTop: 12, padding: '8px 10px',
                            backgroundColor: '#F3EEE0', borderLeft: `3px solid ${C_ROJO}`,
                            fontFamily: '"JetBrains Mono", monospace', fontSize: 10,
                            color: C_ROJO, letterSpacing: '0.1em', fontWeight: 700,
                        }}>
                            USO EXCLUSIVO INTERNO · ACCESO RESTRINGIDO
                        </div>
                    </div>

                    {/* Columna 2: enlaces rapidos */}
                    <div>
                        <div style={colTitle}>Enlaces rápidos</div>
                        <button style={link} onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>
                            · Catálogo
                        </button>
                        <button style={link} onClick={onOpenCarrito}>
                            · Nuevo pedido
                        </button>
                        {tieneNovedades && (
                            <button style={link} onClick={onOpenNovedades}>
                                · Novedades
                            </button>
                        )}
                        {usuario?.admin && (
                            <>
                                <button style={link} onClick={onOpenStock}>
                                    · Admin stock
                                </button>
                                <button style={link} onClick={onOpenPedidos}>
                                    · Historial solicitudes
                                </button>
                            </>
                        )}
                        <button style={{ ...link, color: C_AZUL }} onClick={onOpenManual}>
                            · Manual de uso
                        </button>
                        <button style={link} onClick={onOpenPolicy}>
                            · Política de uso
                        </button>
                        <button style={{ ...link, color: C_MUTED }} onClick={onLogout}>
                            · Cerrar sesión
                        </button>
                    </div>

                    {/* Columna 3: contacto */}
                    <div>
                        <div style={colTitle}>Contacto interno</div>
                        <div style={{ fontSize: 12, color: C_MUTED, marginBottom: 4 }}>Trade Marketing</div>
                        <a href="mailto:jfensterseifer@dreamco.com.ar" style={{ ...link, color: C_AZUL, padding: '0 0 8px' }}>
                            jfensterseifer@dreamco.com.ar
                        </a>
                    </div>

                    {/* Columna 4: sesion del usuario */}
                    <div>
                        <div style={colTitle}>Sesión actual</div>
                        <div style={{ fontSize: 13, fontWeight: 600, color: C_TXT, marginBottom: 2 }}>
                            {usuario?.nombre || '—'}
                            {usuario?.admin && (
                                <span style={{
                                    marginLeft: 6, fontSize: 9, padding: '1px 6px',
                                    backgroundColor: C_ROJO, color: '#FFF',
                                    fontFamily: '"JetBrains Mono", monospace', letterSpacing: '0.1em',
                                }}>ADMIN</span>
                            )}
                        </div>
                        <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: C_MUTED }}>
                            {usuario?.mail || ''}
                        </div>
                        {!usuario?.admin && usuario?.canales?.length > 0 && (
                            <div style={{ marginTop: 6, fontSize: 11, color: C_MUTED }}>
                                Canales: <b style={{ color: C_AZUL }}>{usuario.canales.join(', ')}</b>
                            </div>
                        )}
                        {!usuario?.admin && usuario?.tipos?.length > 0 && (
                            <div style={{ marginTop: 4, fontSize: 11, color: C_MUTED }}>
                                Tipos: <b style={{ color: C_AZUL }}>{usuario.tipos.join(', ')}</b>
                            </div>
                        )}
                    </div>
                </div>

                {/* Línea legal */}
                <div style={{
                    marginTop: 28, paddingTop: 14,
                    borderTop: `1px solid ${C_BORDE}`,
                    fontFamily: '"JetBrains Mono", monospace', fontSize: 10,
                    color: C_MUTED, letterSpacing: '0.03em', lineHeight: 1.6,
                }}>
                    © {anio} <b style={{ color: C_TXT }}>Dreamco S.A.</b> — Buenos Aires, Argentina. Uso exclusivo interno. Todos los derechos reservados.
                    <br />
                    Este sistema contiene información comercial y técnica confidencial.
                    Su difusión, reproducción o uso no autorizado configura incumplimiento y puede ser sancionado
                    conforme a las Leyes <b>Nº 26.388</b> (Delitos Informáticos), <b>Nº 25.326</b> (Protección de Datos Personales)
                    y <b>Nº 24.766</b> (Confidencialidad Comercial) de la República Argentina.
                    <button onClick={onOpenPolicy} style={{
                        background: 'transparent', border: 'none', color: C_AZUL, cursor: 'pointer',
                        fontFamily: 'inherit', fontSize: 10, letterSpacing: '0.03em',
                        padding: 0, marginLeft: 4, textDecoration: 'underline',
                    }}>
                        Ver política de uso completa →
                    </button>
                </div>
            </div>
        </footer>
    );
}

// ==================== POLICY MODAL ====================
function PolicyModal({ onClose }) {
    const C_AZUL = '#2E2E7F';
    const C_ROJO = '#E85050';
    const C_TXT = '#1A1A40';
    const C_MUTED = '#6B6B7E';
    const C_BORDE = '#E0DED8';

    useEffect(() => {
        const h = (e) => { if (e.key === 'Escape') onClose(); };
        window.addEventListener('keydown', h);
        return () => window.removeEventListener('keydown', h);
    }, [onClose]);

    return (
        <div onClick={onClose} style={{
            position: 'fixed', inset: 0,
            backgroundColor: 'rgba(46,46,127,0.6)', zIndex: 300,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            padding: 20, backdropFilter: 'blur(3px)',
        }}>
            <div onClick={(e) => e.stopPropagation()} style={{
                maxWidth: 640, maxHeight: '90vh', overflow: 'auto',
                background: '#FFFFFF', border: `1px solid ${C_BORDE}`,
                borderTop: `4px solid ${C_AZUL}`,
                padding: '28px 32px',
            }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 16 }}>
                    <div>
                        <div style={{ fontSize: 10, letterSpacing: '0.2em', color: C_ROJO, textTransform: 'uppercase', fontWeight: 700, marginBottom: 4, fontFamily: '"JetBrains Mono", monospace' }}>
                            Dreamco S.A. · Argentina
                        </div>
                        <h2 style={{ fontSize: 22, margin: 0, color: C_AZUL, fontWeight: 700 }}>Política de uso interno</h2>
                    </div>
                    <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                        <X size={20} strokeWidth={2.5} color={C_MUTED} />
                    </button>
                </div>

                <div style={{ fontSize: 13, lineHeight: 1.6, color: C_TXT }}>
                    <p style={{ marginTop: 0 }}>
                        Este sistema (<b>Dreamco POP</b>) es una herramienta <b>exclusivamente interna</b> de
                        Dreamco S.A. destinada a la gestión de material de Punto de Venta (POP) por parte
                        del equipo de Trade Marketing y usuarios autorizados expresamente por la compañía.
                    </p>

                    <h3 style={{ fontSize: 14, marginTop: 18, marginBottom: 8, color: C_AZUL }}>1. Acceso autorizado</h3>
                    <p>
                        El acceso se otorga únicamente a usuarios incluidos en la lista blanca aprobada por
                        la administración. El intento de acceso con credenciales no autorizadas, o la
                        transferencia de acceso a terceros sin previa autorización, está <b>expresamente prohibido</b>.
                    </p>

                    <h3 style={{ fontSize: 14, marginTop: 18, marginBottom: 8, color: C_AZUL }}>2. Confidencialidad</h3>
                    <p>
                        La información exhibida constituye <b>información comercial confidencial</b>, cuya titularidad corresponde a
                        Dreamco S.A. Su difusión, reproducción o uso no autorizado configura incumplimiento
                        contractual y puede ser sancionado conforme a:
                    </p>
                    <ul style={{ paddingLeft: 20, margin: '8px 0 12px' }}>
                        <li><b>Ley 26.388</b> — Delitos Informáticos (acceso no autorizado a sistemas).</li>
                        <li><b>Ley 25.326</b> — Protección de Datos Personales.</li>
                        <li><b>Ley 24.766</b> — Confidencialidad sobre Información Comercial.</li>
                        <li>Normativa interna de Dreamco S.A. y políticas de empleo vigentes.</li>
                    </ul>

                    <h3 style={{ fontSize: 14, marginTop: 18, marginBottom: 8, color: C_AZUL }}>3. Uso esperado</h3>
                    <p>
                        El usuario se compromete a utilizar el sistema exclusivamente para las tareas
                        operativas vinculadas a Trade Marketing dentro de Dreamco (consulta de stock,
                        generación de pedidos de material POP, aprobación o rechazo de solicitudes).
                    </p>

                    <h3 style={{ fontSize: 14, marginTop: 18, marginBottom: 8, color: C_AZUL }}>4. Trazabilidad</h3>
                    <p>
                        Todas las acciones (ingresos, pedidos, aprobaciones, rechazos, ediciones) quedan
                        registradas con identificación del usuario, fecha y hora. Los registros son utilizados
                        para auditoría interna.
                    </p>

                    <h3 style={{ fontSize: 14, marginTop: 18, marginBottom: 8, color: C_AZUL }}>5. Aceptación</h3>
                    <p style={{ marginBottom: 0 }}>
                        El ingreso al sistema implica la aceptación plena de estas condiciones. En caso de
                        desacuerdo, el usuario debe abstenerse de utilizar la plataforma y notificar a la
                        administración.
                    </p>
                </div>

                <div style={{ marginTop: 24, paddingTop: 16, borderTop: `1px solid ${C_BORDE}`, display: 'flex', justifyContent: 'flex-end' }}>
                    <button onClick={onClose} style={{
                        padding: '12px 24px', background: C_AZUL, color: '#FFFFFF',
                        border: 'none', fontFamily: '"JetBrains Mono", monospace', fontSize: 12,
                        fontWeight: 700, letterSpacing: '0.1em', cursor: 'pointer',
                    }}>
                        ENTENDIDO
                    </button>
                </div>
            </div>
        </div>
    );
}

// ==================== MANUAL MODAL ====================
// Renderiza MANUAL_USUARIO.md (importado como string raw en build time)
// como modal. Solo accesible para usuarios ya logueados → no se expone
// publicamente aunque el repo GitHub pase a ser público.
function ManualModal({ onClose }) {
    const C_AZUL = '#2E2E7F';
    const C_ROJO = '#E85050';
    const C_TXT = '#1A1A40';
    const C_MUTED = '#6B6B7E';
    const C_BORDE = '#E0DED8';
    const [markdownDeps, setMarkdownDeps] = useState(null);

    useEffect(() => {
        let alive = true;
        Promise.all([
            import('react-markdown'),
            import('remark-gfm'),
        ]).then(([markdownModule, gfmModule]) => {
            if (!alive) return;
            setMarkdownDeps({
                ReactMarkdown: markdownModule.default,
                remarkGfm: gfmModule.default,
            });
        });
        return () => { alive = false; };
    }, []);

    useEffect(() => {
        const h = (e) => { if (e.key === 'Escape') onClose(); };
        window.addEventListener('keydown', h);
        return () => window.removeEventListener('keydown', h);
    }, [onClose]);

    const handlePrint = () => {
        const originalTitle = document.title;
        document.title = ' ';
        document.body.classList.add('printing-manual');
        const restore = () => {
            document.title = originalTitle;
            document.body.classList.remove('printing-manual');
            window.removeEventListener('afterprint', restore);
        };
        window.addEventListener('afterprint', restore);
        setTimeout(() => window.print(), 0);
    };

    // Estilos para los elementos que genera react-markdown (custom renderers).
    const mdComponents = {
        h1: (props) => <h1 style={{ fontSize: 26, color: C_AZUL, fontWeight: 700, margin: '0 0 14px', borderBottom: `3px solid ${C_AZUL}`, paddingBottom: 10 }} {...props} />,
        h2: (props) => <h2 style={{ fontSize: 20, color: C_AZUL, fontWeight: 700, margin: '28px 0 10px' }} {...props} />,
        h3: (props) => <h3 style={{ fontSize: 16, color: C_TXT, fontWeight: 700, margin: '20px 0 8px' }} {...props} />,
        p: (props) => <p style={{ fontSize: 14, lineHeight: 1.6, color: C_TXT, margin: '8px 0' }} {...props} />,
        ul: (props) => <ul style={{ fontSize: 14, lineHeight: 1.6, color: C_TXT, paddingLeft: 24, margin: '8px 0' }} {...props} />,
        ol: (props) => <ol style={{ fontSize: 14, lineHeight: 1.6, color: C_TXT, paddingLeft: 24, margin: '8px 0' }} {...props} />,
        li: (props) => <li style={{ margin: '4px 0' }} {...props} />,
        a: (props) => <a style={{ color: C_AZUL, textDecoration: 'underline' }} target="_blank" rel="noopener noreferrer" {...props} />,
        code: ({ inline, ...props }) => inline
            ? <code style={{ background: '#F3EEE0', padding: '2px 6px', fontFamily: '"JetBrains Mono", Consolas, monospace', fontSize: 12, color: C_AZUL, borderRadius: 2 }} {...props} />
            : <code {...props} />,
        pre: (props) => <pre style={{ background: '#F3EEE0', padding: 14, fontFamily: '"JetBrains Mono", Consolas, monospace', fontSize: 12, color: C_TXT, overflow: 'auto', borderLeft: `3px solid ${C_AZUL}`, margin: '12px 0' }} {...props} />,
        blockquote: (props) => <blockquote style={{ borderLeft: `4px solid ${C_ROJO}`, background: '#F3EEE0', margin: '14px 0', padding: '10px 16px', color: C_TXT, fontStyle: 'italic', fontSize: 14 }} {...props} />,
        table: (props) => <div style={{ overflow: 'auto', margin: '14px 0' }}><table style={{ borderCollapse: 'collapse', width: '100%', fontSize: 13 }} {...props} /></div>,
        thead: (props) => <thead style={{ background: C_AZUL, color: '#FFFFFF' }} {...props} />,
        th: (props) => <th style={{ padding: '10px 12px', textAlign: 'left', fontSize: 11, letterSpacing: '0.05em' }} {...props} />,
        td: (props) => <td style={{ padding: '8px 12px', borderBottom: `1px solid ${C_BORDE}`, verticalAlign: 'top' }} {...props} />,
        hr: (props) => <hr style={{ border: 'none', borderTop: `1px solid ${C_BORDE}`, margin: '24px 0' }} {...props} />,
        strong: (props) => <strong style={{ color: C_TXT, fontWeight: 700 }} {...props} />,
    };

    if (!markdownDeps) {
        return (
            <div onClick={onClose} style={{
                position: 'fixed', inset: 0,
                backgroundColor: 'rgba(46,46,127,0.6)', zIndex: 300,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                padding: 20, backdropFilter: 'blur(3px)',
            }}>
                <div onClick={(e) => e.stopPropagation()} style={{
                    width: '100%', maxWidth: 420,
                    background: '#FFFFFF', border: `1px solid ${C_BORDE}`,
                    borderTop: `4px solid ${C_AZUL}`,
                    padding: 28,
                    textAlign: 'center',
                    fontFamily: '"JetBrains Mono", monospace',
                    fontSize: 12,
                    color: C_MUTED,
                    letterSpacing: '0.1em',
                }}>
                    CARGANDO MANUAL...
                </div>
            </div>
        );
    }

    const { ReactMarkdown, remarkGfm } = markdownDeps;

    return (
        <div onClick={onClose} style={{
            position: 'fixed', inset: 0,
            backgroundColor: 'rgba(46,46,127,0.6)', zIndex: 300,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            padding: 20, backdropFilter: 'blur(3px)',
        }}>
            <div onClick={(e) => e.stopPropagation()} style={{
                width: '100%', maxWidth: 860, maxHeight: '92vh',
                background: '#FFFFFF', border: `1px solid ${C_BORDE}`,
                borderTop: `4px solid ${C_AZUL}`,
                display: 'flex', flexDirection: 'column',
            }}>
                {/* Header sticky */}
                <div style={{
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    padding: '18px 28px', borderBottom: `1px solid ${C_BORDE}`,
                    background: '#FAFAF7',
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                        <BookOpen size={20} strokeWidth={2} color={C_AZUL} />
                        <div>
                            <div style={{ fontSize: 10, letterSpacing: '0.2em', color: C_ROJO, textTransform: 'uppercase', fontWeight: 700, fontFamily: '"JetBrains Mono", monospace' }}>
                                Dreamco POP · Documentación
                            </div>
                            <h2 style={{ fontSize: 17, margin: '2px 0 0', color: C_AZUL, fontWeight: 700 }}>Manual de usuario</h2>
                        </div>
                    </div>
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                        <button
                            onClick={handlePrint}
                            title="Exportar PDF"
                            style={{ background: 'transparent', border: `1.5px solid ${C_AZUL}`, cursor: 'pointer', padding: '5px 10px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 6, color: C_AZUL, fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700, letterSpacing: '0.05em' }}
                        >
                            <Printer size={13} strokeWidth={2.5} /> PDF
                        </button>
                        <button onClick={onClose} style={{ background: 'transparent', border: 'none', cursor: 'pointer', padding: 4 }}>
                            <X size={22} strokeWidth={2.5} color={C_MUTED} />
                        </button>
                    </div>
                </div>

                {/* Contenido scrolleable en pantalla */}
                <div style={{ flex: 1, overflow: 'auto', padding: '24px 28px' }}>
                    <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
                        {manualMarkdown}
                    </ReactMarkdown>
                </div>
                <style>{`
                    .manual-print-portal { display: none; }
                    @media print {
                        @page { size: A4; margin: 1.2cm; }
                        html, body { height: auto !important; overflow: visible !important; background: #fff !important; margin: 0 !important; padding: 0 !important; }
                        body.printing-manual > *:not(.manual-print-portal) { display: none !important; }
                        body.printing-manual .manual-print-portal { display: block !important; background: #fff !important; color: #000 !important; }
                    }
                `}</style>
                {createPortal(
                    <div className="manual-print-portal">
                        <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
                            {manualMarkdown}
                        </ReactMarkdown>
                    </div>,
                    document.body
                )}

                {/* Footer */}
                <div style={{
                    padding: '14px 28px', borderTop: `1px solid ${C_BORDE}`,
                    background: '#FAFAF7', display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    fontSize: 11, color: C_MUTED, fontFamily: '"JetBrains Mono", monospace', letterSpacing: '0.05em',
                }}>
                    <span>ESC para cerrar</span>
                    <button onClick={onClose} style={{
                        padding: '8px 16px', background: C_AZUL, color: '#FFFFFF',
                        border: 'none', fontFamily: 'inherit', fontSize: 11,
                        fontWeight: 700, letterSpacing: '0.08em', cursor: 'pointer',
                    }}>
                        CERRAR
                    </button>
                </div>
            </div>
        </div>
    );
}

// ==================== AUTH SCREEN (Login / Register / Verify / Forgot / Reset) ====================
// Sistema de auth real contra Supabase + JWT. Reemplaza al login simple anterior.
// 5 modos:
// ==================== WHITELIST ADMIN (Fase 6K-D) ====================

const TIPOS_EXCLUIDOS_DEFAULT = new Set([
    'ACTIVOS',
    'MERCHANDISING',
    'MUESTRAS',
    'PRODUCTO',
    'ELEM. ACTIVACION PDV',
]);

function WhitelistForm({ initialData, opcionesDisponibles, depositos, onSubmit, onCancel }) {
    const esEdicion = !!initialData;
    const tiposDisponibles = opcionesDisponibles.tipos || [];
    const canalesDisponibles = opcionesDisponibles.canales || [];

    const defaultTipos = tiposDisponibles.filter(t => !TIPOS_EXCLUIDOS_DEFAULT.has(t));

    const [form, setForm] = React.useState(() => initialData || {
        mail: '', nombre_sugerido: '', telefono_sugerido: '',
        admin: false,
        canales: [],
        tipos: defaultTipos,
        depositos_operador: [],
        notas: '',
        enviar_invitacion: true,
    });
    const [saving, setSaving] = React.useState(false);
    const [error, setError] = React.useState('');

    const toggleCanal = (c) => setForm(f => ({
        ...f,
        canales: f.canales.includes(c) ? f.canales.filter(x => x !== c) : [...f.canales, c],
    }));

    const toggleTipo = (t) => setForm(f => ({
        ...f,
        tipos: f.tipos.includes(t) ? f.tipos.filter(x => x !== t) : [...f.tipos, t],
    }));

    const handleSubmit = async (e) => {
        e.preventDefault();
        if (!form.mail.trim()) { setError('El mail es obligatorio.'); return; }
        setSaving(true); setError('');
        try { await onSubmit(form); }
        catch (err) { setError(err.message || 'Error al guardar.'); }
        finally { setSaving(false); }
    };

    const inputStyle = {
        width: '100%', padding: '10px 12px', boxSizing: 'border-box',
        border: '1.5px solid #D0CFC8', fontFamily: '"JetBrains Mono", monospace',
        fontSize: 13, color: '#1A1A40', outline: 'none', backgroundColor: '#FAFAF7',
    };
    const labelStyle = {
        display: 'block', fontSize: 11, fontWeight: 600,
        letterSpacing: '0.08em', color: '#6B6B7E', marginBottom: 6,
        textTransform: 'uppercase',
    };
    const chipBase = {
        display: 'inline-flex', alignItems: 'center', padding: '5px 11px',
        fontSize: 11, fontFamily: '"JetBrains Mono", monospace',
        fontWeight: 600, letterSpacing: '0.04em', cursor: 'pointer',
        borderRadius: 2, border: '1.5px solid transparent', margin: '3px',
        userSelect: 'none',
    };

    return (
        <form onSubmit={handleSubmit}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#2E2E7F',
                letterSpacing: '0.1em', textTransform: 'uppercase', marginBottom: 20 }}>
                {esEdicion ? `EDITAR · ${initialData.mail}` : 'NUEVA ENTRADA'}
            </div>

            {error && (
                <div style={{ backgroundColor: '#FEF2F2', border: '1px solid #FCA5A5',
                    color: '#991B1B', padding: '10px 12px', fontSize: 12, marginBottom: 16 }}>
                    {error}
                </div>
            )}

            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>Mail *</label>
                <input type="email" required value={form.mail} disabled={esEdicion}
                    onChange={e => setForm(f => ({ ...f, mail: e.target.value }))}
                    style={{ ...inputStyle, backgroundColor: esEdicion ? '#F0F0EB' : '#FAFAF7' }} />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16 }}>
                <div>
                    <label style={labelStyle}>Nombre sugerido</label>
                    <input type="text" value={form.nombre_sugerido}
                        onChange={e => setForm(f => ({ ...f, nombre_sugerido: e.target.value }))}
                        style={inputStyle} />
                </div>
                <div>
                    <label style={labelStyle}>Teléfono sugerido</label>
                    <input type="text" value={form.telefono_sugerido}
                        onChange={e => setForm(f => ({ ...f, telefono_sugerido: e.target.value }))}
                        style={inputStyle} />
                </div>
            </div>

            <div style={{ marginBottom: 16, display: 'flex', alignItems: 'center', gap: 10 }}>
                <input type="checkbox" id="wl-admin" checked={form.admin}
                    onChange={e => setForm(f => ({ ...f, admin: e.target.checked }))}
                    style={{ width: 16, height: 16, cursor: 'pointer' }} />
                <label htmlFor="wl-admin" style={{ fontSize: 13, cursor: 'pointer',
                    fontFamily: '"JetBrains Mono", monospace', fontWeight: 600, color: '#1A1A40' }}>
                    Administrador (acceso total, sin restricciones)
                </label>
            </div>

            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>
                    Canales &nbsp;
                    <span style={{ fontWeight: 400, color: '#9B9B9B', textTransform: 'none' }}>
                        — vacío = sin restricción
                    </span>
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {canalesDisponibles.map(c => {
                        const activo = form.canales.includes(c);
                        return (
                            <span key={c} onClick={() => toggleCanal(c)} style={{
                                ...chipBase,
                                backgroundColor: activo ? '#2E2E7F' : '#F5F5F0',
                                color: activo ? '#FFF' : '#6B6B7E',
                                borderColor: activo ? '#2E2E7F' : '#D0CFC8',
                            }}>
                                {c}
                            </span>
                        );
                    })}
                </div>
            </div>

            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>
                    Tipos de artículo &nbsp;
                    <span style={{ fontWeight: 400, color: '#9B9B9B', textTransform: 'none' }}>
                        — vacío = sin restricción · default excluye los 5 tipos internos
                    </span>
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {tiposDisponibles.map(t => {
                        const activo = form.tipos.includes(t);
                        const esExcluidoDefault = TIPOS_EXCLUIDOS_DEFAULT.has(t);
                        return (
                            <span key={t} onClick={() => toggleTipo(t)} style={{
                                ...chipBase,
                                backgroundColor: activo ? '#059669' : '#F5F5F0',
                                color: activo ? '#FFF' : esExcluidoDefault ? '#DC2626' : '#6B6B7E',
                                borderColor: activo ? '#059669' : esExcluidoDefault ? '#FCA5A5' : '#D0CFC8',
                            }}
                            title={esExcluidoDefault ? 'Excluido por defecto (tipo interno)' : ''}>
                                {t}
                            </span>
                        );
                    })}
                </div>
                <div style={{ marginTop: 6, fontSize: 11, color: '#9B9B9B' }}>
                    Los chips en <span style={{ color: '#DC2626', fontWeight: 600 }}>rojo</span> son tipos internos excluidos por defecto.
                </div>
            </div>

            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>Depósitos operador</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {depositos.map(d => {
                        const activo = form.depositos_operador.includes(d.id);
                        return (
                            <span key={d.id} onClick={() => {
                                setForm(f => ({
                                    ...f,
                                    depositos_operador: activo
                                        ? f.depositos_operador.filter(x => x !== d.id)
                                        : [...f.depositos_operador, d.id],
                                }));
                            }} style={{
                                ...chipBase,
                                backgroundColor: activo ? '#D97706' : '#F5F5F0',
                                color: activo ? '#FFF' : '#6B6B7E',
                                borderColor: activo ? '#D97706' : '#D0CFC8',
                            }}>
                                {d.nombre}
                            </span>
                        );
                    })}
                </div>
            </div>

            <div style={{ marginBottom: 16 }}>
                <label style={labelStyle}>Notas</label>
                <textarea value={form.notas} rows={2}
                    onChange={e => setForm(f => ({ ...f, notas: e.target.value }))}
                    style={{ ...inputStyle, resize: 'vertical', minHeight: 48 }} />
            </div>

            {!esEdicion && (
                <div style={{ marginBottom: 20, display: 'flex', alignItems: 'center', gap: 10,
                    padding: '10px 14px', backgroundColor: '#EEF2FF', border: '1px solid #C7D2FE' }}>
                    <input type="checkbox" id="wl-invitar" checked={form.enviar_invitacion}
                        onChange={e => setForm(f => ({ ...f, enviar_invitacion: e.target.checked }))}
                        style={{ width: 16, height: 16, cursor: 'pointer' }} />
                    <label htmlFor="wl-invitar" style={{ fontSize: 13, cursor: 'pointer',
                        fontFamily: '"JetBrains Mono", monospace', color: '#2E2E7F', fontWeight: 600 }}>
                        Enviar mail de invitación al usuario
                    </label>
                </div>
            )}

            <div style={{ display: 'flex', gap: 10, paddingTop: 12, borderTop: '1px solid #E0DED8' }}>
                <button type="submit" disabled={saving} style={{
                    padding: '10px 22px', backgroundColor: saving ? '#CCC' : '#2E2E7F',
                    color: '#FFF', border: 'none', cursor: saving ? 'not-allowed' : 'pointer',
                    fontSize: 12, fontFamily: '"JetBrains Mono", monospace',
                    fontWeight: 700, letterSpacing: '0.06em',
                }}>
                    {saving ? 'GUARDANDO…' : 'GUARDAR'}
                </button>
                <button type="button" onClick={onCancel} style={{
                    padding: '10px 22px', backgroundColor: '#FFF', color: '#2E2E7F',
                    border: '1.5px solid #2E2E7F', cursor: 'pointer',
                    fontSize: 12, fontFamily: '"JetBrains Mono", monospace',
                    fontWeight: 700, letterSpacing: '0.06em',
                }}>
                    CANCELAR
                </button>
            </div>
        </form>
    );
}

function WhitelistBulkPanel({ opcionesDisponibles, onClose }) {
    const [campo, setCampo] = React.useState('canales');
    const [valor, setValor] = React.useState('');
    const [operacion, setOperacion] = React.useState('agregar');
    const [loading, setLoading] = React.useState(false);
    const [resultado, setResultado] = React.useState(null);
    const [error, setError] = React.useState('');

    const opciones = campo === 'canales'
        ? (opcionesDisponibles.canales || [])
        : (opcionesDisponibles.tipos || []);

    const handleAplicar = async () => {
        if (!valor) { setError('Seleccioná un valor.'); return; }
        setLoading(true); setError(''); setResultado(null);
        try {
            const data = await apiCall('/api/admin/whitelist/bulk', {
                method: 'POST',
                body: { campo, valor, operacion },
            });
            setResultado(data.afectadas);
        } catch (err) {
            setError(err.message || 'Error al aplicar.');
        } finally {
            setLoading(false);
        }
    };

    const btnStyle = (activo, color) => ({
        padding: '8px 16px', border: `1.5px solid ${color}`,
        backgroundColor: activo ? color : '#FFF', color: activo ? '#FFF' : color,
        cursor: 'pointer', fontSize: 12,
        fontFamily: '"JetBrains Mono", monospace', fontWeight: 700,
    });

    return (
        <div style={{ padding: '20px 24px', backgroundColor: '#FAFAF7',
            border: '2px solid #D97706', marginBottom: 20 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#D97706',
                letterSpacing: '0.1em', textTransform: 'uppercase', marginBottom: 16 }}>
                APLICAR A TODOS LOS USUARIOS RESTRINGIDOS
            </div>
            <div style={{ fontSize: 12, color: '#6B6B7E', marginBottom: 16 }}>
                Agrega o quita un valor de <b>todos</b> los usuarios que ya tienen lista explícita.
                Usuarios sin restricción (lista vacía) no se ven afectados.
            </div>

            {error && <div style={{ color: '#DC2626', fontSize: 12, marginBottom: 12 }}>{error}</div>}
            {resultado !== null && (
                <div style={{ color: '#059669', fontSize: 12, marginBottom: 12, fontWeight: 700 }}>
                    Operación aplicada sobre {resultado} entradas.
                </div>
            )}

            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'flex-end' }}>
                <div>
                    <div style={{ fontSize: 11, color: '#6B6B7E', marginBottom: 4, letterSpacing: '0.05em' }}>CAMPO</div>
                    <div style={{ display: 'flex', gap: 6 }}>
                        <button type="button" onClick={() => { setCampo('canales'); setValor(''); }}
                            style={btnStyle(campo === 'canales', '#2E2E7F')}>CANALES</button>
                        <button type="button" onClick={() => { setCampo('tipos'); setValor(''); }}
                            style={btnStyle(campo === 'tipos', '#2E2E7F')}>TIPOS</button>
                    </div>
                </div>
                <div>
                    <div style={{ fontSize: 11, color: '#6B6B7E', marginBottom: 4, letterSpacing: '0.05em' }}>OPERACIÓN</div>
                    <div style={{ display: 'flex', gap: 6 }}>
                        <button type="button" onClick={() => setOperacion('agregar')}
                            style={btnStyle(operacion === 'agregar', '#059669')}>AGREGAR</button>
                        <button type="button" onClick={() => setOperacion('quitar')}
                            style={btnStyle(operacion === 'quitar', '#DC2626')}>QUITAR</button>
                    </div>
                </div>
                <div style={{ flex: 1, minWidth: 160 }}>
                    <div style={{ fontSize: 11, color: '#6B6B7E', marginBottom: 4, letterSpacing: '0.05em' }}>VALOR</div>
                    <select value={valor} onChange={e => setValor(e.target.value)}
                        style={{ width: '100%', padding: '9px 12px', border: '1.5px solid #D0CFC8',
                            fontFamily: '"JetBrains Mono", monospace', fontSize: 12, outline: 'none' }}>
                        <option value="">— seleccionar —</option>
                        {opciones.map(o => <option key={o} value={o}>{o}</option>)}
                    </select>
                </div>
                <button type="button" onClick={handleAplicar} disabled={loading || !valor}
                    style={{ padding: '9px 18px', backgroundColor: loading ? '#CCC' : '#D97706',
                        color: '#FFF', border: 'none', cursor: loading ? 'not-allowed' : 'pointer',
                        fontSize: 12, fontFamily: '"JetBrains Mono", monospace',
                        fontWeight: 700, letterSpacing: '0.06em', opacity: !valor ? 0.5 : 1 }}>
                    {loading ? '…' : 'APLICAR'}
                </button>
                <button type="button" onClick={onClose}
                    style={{ padding: '9px 14px', backgroundColor: '#FFF', color: '#6B6B7E',
                        border: '1.5px solid #D0CFC8', cursor: 'pointer',
                        fontSize: 12, fontFamily: '"JetBrains Mono", monospace', fontWeight: 700 }}>
                    CERRAR
                </button>
            </div>
        </div>
    );
}

function AdminWhitelistSidebar({ onClose }) {
    const [items, setItems] = React.useState([]);
    const [total, setTotal] = React.useState(0);
    const [loading, setLoading] = React.useState(true);
    const [error, setError] = React.useState('');
    const [vista, setVista] = React.useState('lista');
    const [editando, setEditando] = React.useState(null);
    const [depositos, setDepositos] = React.useState([]);
    const [opciones, setOpciones] = React.useState({ tipos: [], canales: [] });
    const [search, setSearch] = React.useState('');
    const [eliminando, setEliminando] = React.useState('');
    const [showBulk, setShowBulk] = React.useState(false);

    const cargar = () => {
        setLoading(true); setError('');
        apiCall('/api/admin/whitelist?limit=200')
            .then(data => { setItems(data.items || []); setTotal(data.total || 0); })
            .catch(err => setError(err.message || 'No se pudo cargar la whitelist.'))
            .finally(() => setLoading(false));
    };

    React.useEffect(() => {
        cargar();
        apiCall('/api/admin/productos/opciones')
            .then(data => setOpciones({
                tipos: (data.tipos || []).filter(Boolean).sort(),
                canales: (data.canal || []).filter(Boolean).sort(),
            }))
            .catch(() => {});
        apiCall('/api/admin/depositos?solo_activos=false')
            .then(data => setDepositos(data.items || []))
            .catch(() => {});
    }, []);

    const handleGuardar = async (form) => {
        // Strip campos de solo-lectura que vienen de la API pero no acepta el schema
        const { agregado_en, ...body } = form;
        if (vista === 'nuevo') {
            await apiCall('/api/admin/whitelist', { method: 'POST', body });
        } else {
            await apiCall(
                `/api/admin/whitelist/${encodeURIComponent(editando.mail)}`,
                { method: 'PUT', body }
            );
        }
        setVista('lista'); setEditando(null);
        cargar();
    };

    const handleEliminar = async (mail) => {
        if (!window.confirm(
            `¿Eliminar ${mail} de la whitelist?\n\n` +
            `El usuario conservará su cuenta si ya se registró, ` +
            `pero no podrá renovar permisos.`
        )) return;
        setEliminando(mail); setError('');
        try {
            await apiCall(`/api/admin/whitelist/${encodeURIComponent(mail)}`, { method: 'DELETE' });
            cargar();
        } catch (err) {
            setError(err.message || 'Error al eliminar.');
        } finally {
            setEliminando('');
        }
    };

    const filtrados = search.trim()
        ? items.filter(it =>
            it.mail.toLowerCase().includes(search.toLowerCase()) ||
            (it.nombre_sugerido || '').toLowerCase().includes(search.toLowerCase())
        )
        : items;

    return (
        <div onClick={onClose} style={{
            position: 'fixed', inset: 0, backgroundColor: 'rgba(46,46,127,0.5)',
            zIndex: 220, display: 'flex', justifyContent: 'flex-end', backdropFilter: 'blur(2px)',
        }}>
            <div onClick={e => e.stopPropagation()} style={{
                width: '100%', maxWidth: 800, backgroundColor: '#FAFAF7',
                height: '100%', overflow: 'hidden', borderLeft: '2px solid #2E2E7F',
                display: 'flex', flexDirection: 'column',
            }}>
                <div style={{ padding: '20px 24px', borderBottom: '2px solid #2E2E7F',
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    flexShrink: 0 }}>
                    <div>
                        <div style={{ fontSize: 11, letterSpacing: '0.15em', color: '#E85050',
                            textTransform: 'uppercase', fontWeight: 700,
                            fontFamily: '"JetBrains Mono", monospace', marginBottom: 4 }}>
                            ADMIN · WHITELIST
                        </div>
                        <div style={{ fontSize: 15, fontWeight: 700, color: '#1A1A40' }}>
                            {vista === 'lista'
                                ? `${total} entrada${total !== 1 ? 's' : ''}`
                                : vista === 'nuevo' ? 'Nueva entrada'
                                : `Editar · ${editando?.mail}`}
                        </div>
                    </div>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                        {vista === 'lista' && (
                            <>
                                <button onClick={() => setShowBulk(v => !v)} style={{
                                    padding: '8px 14px', backgroundColor: showBulk ? '#D97706' : '#FFF',
                                    color: showBulk ? '#FFF' : '#D97706',
                                    border: '1.5px solid #D97706', cursor: 'pointer',
                                    fontSize: 11, fontFamily: '"JetBrains Mono", monospace',
                                    fontWeight: 700, letterSpacing: '0.05em',
                                }}>
                                    APLICAR A TODOS
                                </button>
                                <button onClick={() => setVista('nuevo')} style={{
                                    padding: '8px 16px', backgroundColor: '#2E2E7F', color: '#FFF',
                                    border: 'none', cursor: 'pointer', fontSize: 12,
                                    fontFamily: '"JetBrains Mono", monospace',
                                    fontWeight: 700, letterSpacing: '0.06em',
                                }}>
                                    + NUEVA ENTRADA
                                </button>
                            </>
                        )}
                        <button onClick={onClose} style={{
                            background: 'none', border: '1.5px solid #2E2E7F',
                            cursor: 'pointer', fontSize: 18, color: '#2E2E7F',
                            width: 36, height: 36, display: 'flex',
                            alignItems: 'center', justifyContent: 'center',
                        }}>✕</button>
                    </div>
                </div>

                <div style={{ flex: 1, overflow: 'auto', padding: '20px 24px' }}>
                    {error && (
                        <div style={{ backgroundColor: '#FEF2F2', border: '1px solid #FCA5A5',
                            color: '#991B1B', padding: '10px 12px', fontSize: 12, marginBottom: 16 }}>
                            {error}
                        </div>
                    )}

                    {vista !== 'lista' ? (
                        <WhitelistForm
                            initialData={vista === 'editar' ? editando : null}
                            opcionesDisponibles={opciones}
                            depositos={depositos}
                            onSubmit={handleGuardar}
                            onCancel={() => { setVista('lista'); setEditando(null); }}
                        />
                    ) : (
                        <>
                            {showBulk && (
                                <WhitelistBulkPanel
                                    opcionesDisponibles={opciones}
                                    onClose={() => { setShowBulk(false); cargar(); }}
                                />
                            )}

                            <div style={{ marginBottom: 16 }}>
                                <input type="text" placeholder="Buscar por mail o nombre…"
                                    value={search} onChange={e => setSearch(e.target.value)}
                                    style={{ width: '100%', padding: '10px 12px', boxSizing: 'border-box',
                                        border: '1.5px solid #D0CFC8', fontSize: 13,
                                        fontFamily: '"JetBrains Mono", monospace', outline: 'none' }} />
                            </div>

                            {loading ? (
                                <div style={{ color: '#6B6B7E', fontSize: 13 }}>Cargando…</div>
                            ) : filtrados.length === 0 ? (
                                <div style={{ color: '#6B6B7E', fontSize: 13 }}>
                                    {search ? 'Sin resultados.' : 'La whitelist está vacía.'}
                                </div>
                            ) : (
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                    {filtrados.map(it => (
                                        <div key={it.mail} style={{
                                            border: '1px solid #E0DED8', backgroundColor: '#FFF',
                                            padding: '12px 16px', display: 'flex',
                                            justifyContent: 'space-between',
                                            alignItems: 'flex-start', gap: 12,
                                        }}>
                                            <div style={{ flex: 1, minWidth: 0 }}>
                                                <div style={{ display: 'flex', alignItems: 'center',
                                                    gap: 8, marginBottom: 4, flexWrap: 'wrap' }}>
                                                    <span style={{ fontSize: 13, fontWeight: 700,
                                                        color: '#1A1A40',
                                                        fontFamily: '"JetBrains Mono", monospace' }}>
                                                        {it.mail}
                                                    </span>
                                                    {it.admin && (
                                                        <span style={{ fontSize: 9,
                                                            backgroundColor: '#E85050', color: '#FFF',
                                                            padding: '1px 6px', letterSpacing: '0.1em',
                                                            fontFamily: '"JetBrains Mono", monospace',
                                                            fontWeight: 700 }}>ADMIN</span>
                                                    )}
                                                </div>
                                                {it.nombre_sugerido && (
                                                    <div style={{ fontSize: 12, color: '#6B6B7E', marginBottom: 6 }}>
                                                        {it.nombre_sugerido}
                                                    </div>
                                                )}
                                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                                                    {(it.canales || []).map(c => (
                                                        <span key={c} style={{ fontSize: 10,
                                                            padding: '2px 7px', backgroundColor: '#EEF2FF',
                                                            color: '#2E2E7F', fontFamily: '"JetBrains Mono", monospace',
                                                            fontWeight: 600 }}>{c}</span>
                                                    ))}
                                                    {(it.tipos || []).map(t => (
                                                        <span key={t} style={{ fontSize: 10,
                                                            padding: '2px 7px', backgroundColor: '#ECFDF5',
                                                            color: '#059669', fontFamily: '"JetBrains Mono", monospace',
                                                            fontWeight: 600 }}>{t}</span>
                                                    ))}
                                                </div>
                                            </div>
                                            <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                                                <button onClick={() => { setEditando(it); setVista('editar'); }}
                                                    style={{ padding: '6px 12px', backgroundColor: '#FFF',
                                                        color: '#2E2E7F', border: '1.5px solid #2E2E7F',
                                                        cursor: 'pointer', fontSize: 11,
                                                        fontFamily: '"JetBrains Mono", monospace',
                                                        fontWeight: 700 }}>EDITAR</button>
                                                <button
                                                    disabled={eliminando === it.mail}
                                                    onClick={() => handleEliminar(it.mail)}
                                                    style={{ padding: '6px 12px', backgroundColor: '#FFF',
                                                        color: '#DC2626', border: '1.5px solid #DC2626',
                                                        cursor: eliminando === it.mail ? 'not-allowed' : 'pointer',
                                                        fontSize: 11, opacity: eliminando === it.mail ? 0.5 : 1,
                                                        fontFamily: '"JetBrains Mono", monospace',
                                                        fontWeight: 700 }}>ELIMINAR</button>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </>
                    )}
                </div>
            </div>
        </div>
    );
}

// ==================== AUTH SCREEN ====================
//   - 'login':    mail + password -> JWT
//   - 'register': nombre + mail + tel + password -> envia OTP
//   - 'verify':   OTP 6 digitos -> JWT (completa registro)
//   - 'forgot':   mail -> envia link de reset al mail
//   - 'reset':    nuevo password (token viene del hash URL #reset?token=XXX)
function AuthScreen({ onAuthOk, adminContacto }) {
    // Detectar token de reset en el URL hash al mount.
    const initialMode = (() => {
        const m = (window.location.hash || '').match(/^#reset\?token=([^&]+)/);
        if (m) return { mode: 'reset', resetToken: decodeURIComponent(m[1]) };
        return { mode: 'login', resetToken: '' };
    })();

    const [mode, setMode] = useState(initialMode.mode);
    const [resetToken] = useState(initialMode.resetToken);

    // Campos compartidos (no todos visibles en cada modo)
    const [mail, setMail] = useState('');
    const [password, setPassword] = useState('');
    const [passwordConfirm, setPasswordConfirm] = useState('');
    const [nombre, setNombre] = useState('');
    const [telefono, setTelefono] = useState('');
    const [codigo, setCodigo] = useState('');

    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const [info, setInfo] = useState('');   // mensajes de exito (ej. "OTP enviado a tu mail")

    const limpiarMensajes = () => { setError(''); setInfo(''); };

    const cambiarA = (nuevoModo) => {
        limpiarMensajes();
        setPassword(''); setPasswordConfirm(''); setCodigo('');
        setMode(nuevoModo);
    };

    // ============== SUBMIT HANDLERS ==============
    const onLogin = async (e) => {
        e.preventDefault(); limpiarMensajes();
        if (!mail.trim() || !password) { setError('Completá mail y contraseña.'); return; }
        setLoading(true);
        try {
            const data = await apiCall('/api/auth/login', { method: 'POST', body: { mail: mail.trim(), password } });
            onAuthOk(data);
        } catch (e) { setError(describeApiError(e)); }
        finally { setLoading(false); }
    };

    const onRegister = async (e) => {
        e.preventDefault(); limpiarMensajes();
        if (!nombre.trim() || !mail.trim() || !telefono.trim() || !password) {
            setError('Completá todos los campos.'); return;
        }
        if (password !== passwordConfirm) { setError('Las contraseñas no coinciden.'); return; }
        setLoading(true);
        try {
            await apiCall('/api/auth/register', {
                method: 'POST',
                body: { mail: mail.trim(), nombre: nombre.trim(), telefono: telefono.trim(), password },
            });
            setInfo(`Enviamos un código de 6 dígitos a ${mail.trim()}. Ingresalo para completar tu registro.`);
            setMode('verify');
        } catch (e) { setError(describeApiError(e)); }
        finally { setLoading(false); }
    };

    const onVerifyOtp = async (e) => {
        e.preventDefault(); limpiarMensajes();
        if (!codigo.trim()) { setError('Ingresá el código que te llegó al mail.'); return; }
        setLoading(true);
        try {
            const data = await apiCall('/api/auth/verify-otp', {
                method: 'POST',
                body: { mail: mail.trim(), codigo: codigo.trim() },
            });
            onAuthOk(data);
        } catch (e) { setError(describeApiError(e)); }
        finally { setLoading(false); }
    };

    const onResendOtp = async () => {
        limpiarMensajes();
        if (!mail.trim()) { setError('Falta el mail.'); return; }
        setLoading(true);
        try {
            const data = await apiCall('/api/auth/resend-otp', { method: 'POST', body: { mail: mail.trim() } });
            setInfo(data.mensaje || 'Se reenvió el código.');
        } catch (e) { setError(describeApiError(e)); }
        finally { setLoading(false); }
    };

    const onForgot = async (e) => {
        e.preventDefault(); limpiarMensajes();
        if (!mail.trim()) { setError('Ingresá tu mail.'); return; }
        setLoading(true);
        try {
            const data = await apiCall('/api/auth/forgot-password', { method: 'POST', body: { mail: mail.trim() } });
            setInfo(data.mensaje || 'Si el mail existe, te enviamos un link para recuperar la contraseña.');
        } catch (e) { setError(describeApiError(e)); }
        finally { setLoading(false); }
    };

    const onReset = async (e) => {
        e.preventDefault(); limpiarMensajes();
        if (!password || !passwordConfirm) { setError('Completá ambos campos.'); return; }
        if (password !== passwordConfirm) { setError('Las contraseñas no coinciden.'); return; }
        setLoading(true);
        try {
            await apiCall('/api/auth/reset-password', {
                method: 'POST',
                body: { token: resetToken, new_password: password },
            });
            setInfo('Contraseña actualizada. Ya podés iniciar sesión.');
            window.history.replaceState({}, '', window.location.pathname); // limpiar hash
            setTimeout(() => cambiarA('login'), 2000);
        } catch (e) { setError(describeApiError(e)); }
        finally { setLoading(false); }
    };

    // ============== ESTILOS COMUNES ==============
    const inputStyle = {
        width: '100%', padding: 12, marginTop: 4,
        border: '1.5px solid #2E2E7F', fontFamily: 'inherit', fontSize: 14,
        boxSizing: 'border-box', backgroundColor: '#FFFFFF', outline: 'none',
    };
    const labelStyle = {
        fontFamily: '"JetBrains Mono", monospace',
        fontSize: 10, color: '#666', letterSpacing: '0.12em',
        display: 'block', fontWeight: 600,
    };
    const primaryBtn = {
        width: '100%', padding: 14, background: '#E85050', color: '#FFFFFF',
        border: 'none', fontFamily: '"JetBrains Mono", monospace', fontSize: 13,
        fontWeight: 700, letterSpacing: '0.12em', cursor: loading ? 'wait' : 'pointer',
        opacity: loading ? 0.6 : 1,
    };
    const linkBtn = {
        background: 'transparent', border: 'none', color: '#2E2E7F',
        fontFamily: '"JetBrains Mono", monospace', fontSize: 11, cursor: 'pointer',
        textDecoration: 'underline', letterSpacing: '0.05em', padding: 4,
    };
    const asterisco = <span style={{ color: '#E85050', marginLeft: 2 }}>*</span>;

    // ============== HEADER TITULOS POR MODO ==============
    const titulos = {
        login:    { t: 'Iniciar sesión',            s: 'Ingresá con tu mail y contraseña.' },
        register: { t: 'Crear cuenta',              s: 'Tu mail tiene que estar autorizado por el admin.' },
        verify:   { t: 'Verificá tu mail',          s: 'Te enviamos un código de 6 dígitos para completar el registro.' },
        forgot:   { t: 'Recuperar contraseña',      s: 'Te enviamos un link al mail para elegir una contraseña nueva.' },
        reset:    { t: 'Elegí tu nueva contraseña', s: 'Mínimo 8 caracteres, al menos 1 mayúscula y 1 número.' },
    };
    const { t: tituloActual, s: subtituloActual } = titulos[mode] || titulos.login;

    // ============== RENDER POR MODO ==============
    return (
        <div style={{
            fontFamily: '"Space Grotesk", -apple-system, system-ui, sans-serif',
            minHeight: '100vh', backgroundColor: '#F8F6F0', color: '#1A1A40',
            display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20,
        }}>
            <link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet" />
            <div style={{
                width: '100%', maxWidth: 460,
                background: '#FFFFFF', border: '1px solid #E0DED8', borderTop: '4px solid #2E2E7F',
                padding: '36px 32px',
            }}>
                <div style={{ textAlign: 'center', marginBottom: 22 }}>
                    <img src="/LOGO_DREAMCO.png" alt="Dreamco" width={56} height={56} style={{ display: 'block', margin: '0 auto 12px' }} />
                    <div style={{ fontSize: 11, letterSpacing: '0.25em', color: '#E85050', textTransform: 'uppercase', fontWeight: 700, marginBottom: 4, fontFamily: '"JetBrains Mono", monospace' }}>
                        Dreamco · Catálogo POP
                    </div>
                    <h1 style={{ fontSize: 22, margin: 0, color: '#2E2E7F', fontWeight: 700 }}>{tituloActual}</h1>
                    <p style={{ fontSize: 13, color: '#6B6B7E', margin: '8px 0 0' }}>{subtituloActual}</p>
                </div>

                {/* Mensajes (error / info) */}
                {error && (
                    <div style={{ padding: 10, background: '#FEF2F2', border: '1.5px solid #E85050', color: '#991B1B', fontSize: 12, fontFamily: '"JetBrains Mono", monospace', marginBottom: 14, letterSpacing: '0.02em' }}>
                        {error}
                    </div>
                )}
                {info && (
                    <div style={{ padding: 10, background: '#ECFDF5', border: '1.5px solid #059669', color: '#065F46', fontSize: 12, fontFamily: '"JetBrains Mono", monospace', marginBottom: 14, letterSpacing: '0.02em' }}>
                        {info}
                    </div>
                )}

                {/* FORM POR MODO */}
                {mode === 'login' && (
                    <form onSubmit={onLogin}>
                        <div style={{ marginBottom: 14 }}>
                            <label style={labelStyle}>MAIL {asterisco}</label>
                            <input type="email" value={mail} onChange={e => setMail(e.target.value)} placeholder="tu@dreamco.com.ar" style={inputStyle} autoFocus />
                        </div>
                        <div style={{ marginBottom: 18 }}>
                            <label style={labelStyle}>CONTRASEÑA {asterisco}</label>
                            <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="••••••••" style={inputStyle} />
                        </div>
                        <button type="submit" disabled={loading} style={primaryBtn}>
                            {loading ? 'INGRESANDO...' : 'INGRESAR'}
                        </button>
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 14, fontSize: 11 }}>
                            <button type="button" onClick={() => cambiarA('forgot')} style={linkBtn}>¿Olvidaste tu contraseña?</button>
                            <button type="button" onClick={() => cambiarA('register')} style={linkBtn}>Crear cuenta</button>
                        </div>
                    </form>
                )}

                {mode === 'register' && (
                    <form onSubmit={onRegister}>
                        <div style={{ marginBottom: 12 }}>
                            <label style={labelStyle}>NOMBRE COMPLETO {asterisco}</label>
                            <input type="text" value={nombre} onChange={e => setNombre(e.target.value)} placeholder="Juan Pérez" style={inputStyle} autoFocus />
                        </div>
                        <div style={{ marginBottom: 12 }}>
                            <label style={labelStyle}>MAIL {asterisco}</label>
                            <input type="email" value={mail} onChange={e => setMail(e.target.value)} placeholder="juan@dreamco.com.ar" style={inputStyle} />
                        </div>
                        <div style={{ marginBottom: 12 }}>
                            <label style={labelStyle}>TELÉFONO {asterisco}</label>
                            <input type="tel" value={telefono} onChange={e => setTelefono(e.target.value)} placeholder="11 1234-5678" style={inputStyle} />
                        </div>
                        <div style={{ marginBottom: 12 }}>
                            <label style={labelStyle}>CONTRASEÑA {asterisco}</label>
                            <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Min 8 chars, 1 mayúscula y 1 número" style={inputStyle} />
                        </div>
                        <div style={{ marginBottom: 18 }}>
                            <label style={labelStyle}>REPETIR CONTRASEÑA {asterisco}</label>
                            <input type="password" value={passwordConfirm} onChange={e => setPasswordConfirm(e.target.value)} placeholder="Tiene que coincidir" style={inputStyle} />
                        </div>
                        <button type="submit" disabled={loading} style={primaryBtn}>
                            {loading ? 'CREANDO...' : 'CREAR CUENTA'}
                        </button>
                        <div style={{ textAlign: 'center', marginTop: 14 }}>
                            <button type="button" onClick={() => cambiarA('login')} style={linkBtn}>← Volver al login</button>
                        </div>
                        {adminContacto && (
                            <p style={{ fontSize: 11, color: '#888', marginTop: 14, textAlign: 'center', lineHeight: 1.5 }}>
                                Si tu mail no está autorizado todavía, pedí acceso a{' '}
                                <a href={`mailto:${adminContacto}`} style={{ color: '#2E2E7F' }}>{adminContacto}</a>.
                            </p>
                        )}
                    </form>
                )}

                {mode === 'verify' && (
                    <form onSubmit={onVerifyOtp}>
                        <div style={{ marginBottom: 10, fontSize: 13, color: '#6B6B7E' }}>
                            Código enviado a: <b style={{ color: '#1A1A40' }}>{mail || '(sin mail)'}</b>
                        </div>
                        <div style={{ marginBottom: 18 }}>
                            <label style={labelStyle}>CÓDIGO DE 6 DÍGITOS {asterisco}</label>
                            <input
                                type="text" inputMode="numeric" maxLength={6}
                                value={codigo} onChange={e => setCodigo(e.target.value.replace(/\D/g, ''))}
                                placeholder="000000"
                                style={{
                                    ...inputStyle,
                                    fontFamily: '"JetBrains Mono", Consolas, monospace',
                                    fontSize: 28, letterSpacing: '0.5em', textAlign: 'center',
                                    fontWeight: 700, color: '#2E2E7F',
                                }}
                                autoFocus
                            />
                        </div>
                        <button type="submit" disabled={loading} style={primaryBtn}>
                            {loading ? 'VERIFICANDO...' : 'VERIFICAR'}
                        </button>
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 14, fontSize: 11 }}>
                            <button type="button" onClick={onResendOtp} style={linkBtn}>Reenviar código</button>
                            <button type="button" onClick={() => cambiarA('login')} style={linkBtn}>← Login</button>
                        </div>
                    </form>
                )}

                {mode === 'forgot' && (
                    <form onSubmit={onForgot}>
                        <div style={{ marginBottom: 18 }}>
                            <label style={labelStyle}>MAIL {asterisco}</label>
                            <input type="email" value={mail} onChange={e => setMail(e.target.value)} placeholder="tu@dreamco.com.ar" style={inputStyle} autoFocus />
                        </div>
                        <button type="submit" disabled={loading} style={primaryBtn}>
                            {loading ? 'ENVIANDO...' : 'ENVIAR LINK DE RECUPERO'}
                        </button>
                        <div style={{ textAlign: 'center', marginTop: 14 }}>
                            <button type="button" onClick={() => cambiarA('login')} style={linkBtn}>← Volver al login</button>
                        </div>
                    </form>
                )}

                {mode === 'reset' && (
                    <form onSubmit={onReset}>
                        <div style={{ marginBottom: 12 }}>
                            <label style={labelStyle}>NUEVA CONTRASEÑA {asterisco}</label>
                            <input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Min 8 chars, 1 mayúscula y 1 número" style={inputStyle} autoFocus />
                        </div>
                        <div style={{ marginBottom: 18 }}>
                            <label style={labelStyle}>REPETIR CONTRASEÑA {asterisco}</label>
                            <input type="password" value={passwordConfirm} onChange={e => setPasswordConfirm(e.target.value)} placeholder="Tiene que coincidir" style={inputStyle} />
                        </div>
                        <button type="submit" disabled={loading} style={primaryBtn}>
                            {loading ? 'GUARDANDO...' : 'CAMBIAR CONTRASEÑA'}
                        </button>
                        <div style={{ textAlign: 'center', marginTop: 14 }}>
                            <button type="button" onClick={() => cambiarA('login')} style={linkBtn}>← Ir al login</button>
                        </div>
                    </form>
                )}

                <p style={{ fontSize: 10, color: '#AAA', textAlign: 'center', marginTop: 20, fontFamily: '"JetBrains Mono", monospace', letterSpacing: '0.05em' }}>
                    EL ACCESO SE VALIDA CONTRA UNA LISTA APROBADA POR DREAMCO
                </p>
            </div>
        </div>
    );
}

// ================================================================
// ALERTAS DE STOCK
// ================================================================

function AlertasSidebar({ catalogo, configAlertas, onConfigChange, onClose }) {
    const [tab, setTab] = React.useState('movimiento');
    const [periodo, setPeriodo] = React.useState(30);
    const [saving, setSaving] = React.useState('');
    const [localConfig, setLocalConfig] = React.useState(() =>
        Object.fromEntries(configAlertas.map(c => [c.tipo, { ...c }]))
    );
    const [imgItem, setImgItem] = React.useState(null);

    const TIPOS_DISPONIBLES = [...new Set(catalogo.map(it => it.t).filter(Boolean))].sort();

    const hoy = new Date();
    const msP = periodo * 86_400_000;
    const cfgMap = Object.fromEntries(configAlertas.map(c => [c.tipo, c]));

    // Tab 1 — Sin movimiento
    const sinMovimiento = catalogo
        .filter(it => !it.o || (hoy - new Date(it.o)) > msP)
        .map(it => ({ ...it, diasSinSalida: it.o ? Math.floor((hoy - new Date(it.o)) / 86_400_000) : null }))
        .sort((a, b) => (b.diasSinSalida ?? 9999) - (a.diasSinSalida ?? 9999));

    // Tab 2 — Por vencer
    const porVencer = catalogo
        .filter(it => {
            if (!it.v) return false;
            const diff = new Date(it.v) - hoy;
            return diff > 0 && diff <= msP;
        })
        .map(it => ({ ...it, diasRestantes: Math.floor((new Date(it.v) - hoy) / 86_400_000) }))
        .sort((a, b) => a.diasRestantes - b.diasRestantes);

    // Tab 4 — Incompletos
    const sinFoto  = catalogo.filter(it => !it.f).sort((a, b) => a.d.localeCompare(b.d));
    const sinMarca = catalogo.filter(it => !it.m || it.m === 'Sin marca').sort((a, b) => a.d.localeCompare(b.d));

    // Tab 3 — Stock bajo (usa config por tipo)
    const stockBajo = catalogo
        .filter(it => {
            const cfg = cfgMap[it.t];
            return cfg && cfg.stock_minimo > 0 && it.a <= cfg.stock_minimo;
        })
        .map(it => {
            const cfg = cfgMap[it.t];
            return {
                ...it,
                stock_minimo: cfg.stock_minimo,
                stock_critico: cfg.stock_critico,
                nivel: it.a <= cfg.stock_critico ? 'critico' : 'bajo',
            };
        })
        .sort((a, b) => a.a - b.a);

    const PERIODO_LABELS = {
        movimiento:   `Sin salidas en los últimos ${periodo} días`,
        vencer:       `Vence en los próximos ${periodo} días`,
        bajo:         'Stock según umbrales configurados',
        config:       'Umbrales por tipo',
        incompletos:  'Ítems sin foto o sin marca registrada',
    };

    const COLOR = { critico: '#E85050', bajo: '#D97706', ok: '#1E7E34' };

    const handleSaveConfig = async (tipo) => {
        const cfg = localConfig[tipo] || { stock_minimo: 0, stock_critico: 0, notas: '' };
        setSaving(tipo);
        try {
            await apiCall(`/api/admin/config/alertas/${encodeURIComponent(tipo)}`, {
                method: 'PUT',
                body: { stock_minimo: Number(cfg.stock_minimo) || 0, stock_critico: Number(cfg.stock_critico) || 0, notas: cfg.notas || '' },
            });
            const updated = await apiCall('/api/admin/config/alertas');
            onConfigChange(updated.items || []);
        } catch (e) {
            alert('Error al guardar: ' + (e.message || e));
        } finally {
            setSaving('');
        }
    };

    const handleDeleteConfig = async (tipo) => {
        if (!window.confirm(`¿Quitar umbrales para "${tipo}"? Ya no generará alertas de stock.`)) return;
        setSaving(tipo);
        try {
            await apiCall(`/api/admin/config/alertas/${encodeURIComponent(tipo)}`, { method: 'DELETE' });
            const updated = await apiCall('/api/admin/config/alertas');
            onConfigChange(updated.items || []);
            setLocalConfig(prev => { const n = { ...prev }; delete n[tipo]; return n; });
        } catch (e) {
            alert('Error: ' + (e.message || e));
        } finally {
            setSaving('');
        }
    };

    const S = {
        overlay: { position: 'fixed', inset: 0, backgroundColor: 'rgba(46,46,127,0.5)', zIndex: 220, display: 'flex', justifyContent: 'flex-end', backdropFilter: 'blur(2px)' },
        panel: { position: 'relative', width: '100%', maxWidth: 680, backgroundColor: '#FAFAF7', height: '100%', overflow: 'hidden', borderLeft: '2px solid #2E2E7F', display: 'flex', flexDirection: 'column' },
        header: { padding: '20px 24px', borderBottom: '2px solid #2E2E7F', display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexShrink: 0, background: '#2E2E7F' },
        mono: { fontFamily: '"JetBrains Mono", monospace' },
        tabBar: { display: 'flex', borderBottom: '1.5px solid #2E2E7F', flexShrink: 0 },
        tabBtn: (active) => ({ flex: 1, padding: '10px 4px', textAlign: 'center', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, letterSpacing: '0.08em', textTransform: 'uppercase', cursor: 'pointer', background: 'none', border: 'none', borderBottom: active ? '2.5px solid #2E2E7F' : '2.5px solid transparent', color: active ? '#2E2E7F' : '#999', fontWeight: active ? 700 : 400 }),
        periodBar: { display: 'flex', gap: 6, padding: '10px 20px', borderBottom: '1px solid #E8E8E4', flexShrink: 0, alignItems: 'center' },
        periodBtn: (active) => ({ padding: '5px 12px', fontFamily: '"JetBrains Mono", monospace', fontSize: 11, fontWeight: 600, cursor: 'pointer', border: '1.5px solid #2E2E7F', background: active ? '#2E2E7F' : 'transparent', color: active ? '#fff' : '#2E2E7F' }),
        list: { overflowY: 'auto', flex: 1 },
        row: { padding: '12px 20px', borderBottom: '1px solid #E8E8E4', display: 'flex', alignItems: 'center', gap: 12 },
        badge: (color) => ({ display: 'inline-block', padding: '2px 8px', borderRadius: 10, fontSize: 10, fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, letterSpacing: '0.05em', background: color + '20', color }),
    };

    const AlertRow = ({ it, right }) => (
        <div style={{ ...S.row, cursor: 'pointer' }} onClick={() => setImgItem(it)}>
            <div style={{ width: 4, alignSelf: 'stretch', background: MARCA_COLORS[it.m]?.bg || '#ccc', borderRadius: 2, flexShrink: 0 }} />
            <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: '#1A1A40', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{it.d}</div>
                <div style={{ display: 'flex', gap: 8, marginTop: 3, alignItems: 'center' }}>
                    <span style={{ ...S.mono, fontSize: 10, color: '#aaa' }}>{it.c}</span>
                    <span style={{ ...S.mono, fontSize: 10, color: '#888', background: '#F0F0EC', padding: '1px 6px', borderRadius: 8 }}>{it.t}</span>
                </div>
            </div>
            <div style={{ textAlign: 'right', flexShrink: 0 }}>{right}</div>
        </div>
    );

    return (
        <div onClick={onClose} style={S.overlay}>
            <div onClick={e => e.stopPropagation()} style={S.panel}>

                {/* Header */}
                <div style={S.header}>
                    <div>
                        <div style={{ ...S.mono, fontSize: 11, letterSpacing: '0.15em', color: '#FFD0D0', textTransform: 'uppercase', fontWeight: 700, marginBottom: 4 }}>
                            ADMIN · ALERTAS
                        </div>
                        <div style={{ fontSize: 15, fontWeight: 700, color: '#fff' }}>
                            {sinMovimiento.length + porVencer.length + stockBajo.length} alerta{sinMovimiento.length + porVencer.length + stockBajo.length !== 1 ? 's' : ''} activas
                        </div>
                        <div style={{ ...S.mono, fontSize: 10, color: 'rgba(255,255,255,0.5)', marginTop: 3 }}>
                            {PERIODO_LABELS[tab]}
                        </div>
                    </div>
                    <button onClick={onClose} style={{ background: 'rgba(255,255,255,0.15)', border: 'none', color: '#fff', width: 30, height: 30, cursor: 'pointer', fontSize: 16, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>✕</button>
                </div>

                {/* Tabs */}
                <div style={S.tabBar}>
                    {[
                        ['movimiento',  `Sin movimiento (${sinMovimiento.length})`],
                        ['vencer',      `Por vencer (${porVencer.length})`],
                        ['bajo',        `Stock bajo (${stockBajo.length})`],
                        ['incompletos', `Incompletos (${sinFoto.length + sinMarca.length})`],
                        ['config',      'Configurar'],
                    ].map(([id, label]) => (
                        <button key={id} style={S.tabBtn(tab === id)} onClick={() => setTab(id)}>{label}</button>
                    ))}
                </div>

                {/* Period selector — visible en tabs 1 y 2 */}
                {(tab === 'movimiento' || tab === 'vencer') && (
                    <div style={S.periodBar}>
                        <span style={{ ...S.mono, fontSize: 10, color: '#999', marginRight: 4 }}>PERÍODO:</span>
                        {[15, 30, 60, 90].map(d => (
                            <button key={d} style={S.periodBtn(periodo === d)} onClick={() => setPeriodo(d)}>{d}d</button>
                        ))}
                        <div style={{ flex: 1 }} />
                        <button
                            onClick={() => {
                                const fecha = new Date().toISOString().slice(0, 10);
                                const datos = tab === 'movimiento' ? sinMovimiento : porVencer;
                                const filas = datos.map(it => ({
                                    'Código': it.c,
                                    'Descripción': it.d,
                                    'Marca': it.m || '',
                                    'Tipo': it.t || '',
                                    ...(tab === 'movimiento'
                                        ? { 'Días sin salida': it.diasSinSalida ?? '', 'Disponible': it.a }
                                        : { 'Días para vencer': it.diasRestantes, 'Vencimiento': it.v, 'Disponible': it.a }),
                                }));
                                descargarXLSX(filas, `alertas_${tab}_${fecha}.xlsx`);
                            }}
                            title="Exportar Excel"
                            style={{ background: 'transparent', border: '1.5px solid #1E7E34', cursor: 'pointer', padding: '4px 8px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 5, color: '#1E7E34', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700, letterSpacing: '0.05em' }}
                        >
                            <Download size={13} strokeWidth={2.5} /> XLS
                        </button>
                    </div>
                )}

                {/* Download bar — solo tab stock bajo */}
                {tab === 'bajo' && stockBajo.length > 0 && (
                    <div style={{ ...S.periodBar, justifyContent: 'flex-end' }}>
                        <button
                            onClick={() => {
                                const fecha = new Date().toISOString().slice(0, 10);
                                const filas = stockBajo.map(it => ({
                                    'Código': it.c,
                                    'Descripción': it.d,
                                    'Marca': it.m || '',
                                    'Tipo': it.t || '',
                                    'Disponible': it.a,
                                    'Mínimo': it.stock_minimo,
                                    'Crítico': it.stock_critico,
                                    'Nivel': it.nivel,
                                }));
                                descargarXLSX(filas, `alertas_stock_bajo_${fecha}.xlsx`);
                            }}
                            title="Exportar Excel"
                            style={{ background: 'transparent', border: '1.5px solid #1E7E34', cursor: 'pointer', padding: '4px 8px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 5, color: '#1E7E34', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700, letterSpacing: '0.05em' }}
                        >
                            <Download size={13} strokeWidth={2.5} /> XLS
                        </button>
                    </div>
                )}

                {/* Tab 1 — Sin movimiento */}
                {tab === 'movimiento' && (
                    <div style={S.list}>
                        {sinMovimiento.length === 0
                            ? <div style={{ padding: 40, textAlign: 'center', color: '#aaa', ...S.mono, fontSize: 12 }}>Sin artículos dormidos en este período</div>
                            : sinMovimiento.map(it => (
                                <AlertRow key={it.c} it={it} right={
                                    <div>
                                        <div style={{ ...S.mono, fontSize: 16, fontWeight: 700, color: '#2E2E7F' }}>{it.diasSinSalida ?? '—'}</div>
                                        <div style={{ ...S.mono, fontSize: 9, color: '#bbb', textTransform: 'uppercase' }}>{it.diasSinSalida != null ? 'días sin salida' : 'nunca despachado'}</div>
                                        <div style={{ marginTop: 4 }}>
                                            <span style={S.badge('#2E2E7F')}>disp: {it.a}</span>
                                        </div>
                                    </div>
                                } />
                            ))
                        }
                    </div>
                )}

                {/* Tab 2 — Por vencer */}
                {tab === 'vencer' && (
                    <div style={S.list}>
                        {porVencer.length === 0
                            ? <div style={{ padding: 40, textAlign: 'center', color: '#aaa', ...S.mono, fontSize: 12 }}>Sin vencimientos en este período</div>
                            : porVencer.map(it => (
                                <AlertRow key={it.c} it={it} right={
                                    <div>
                                        <div style={{ ...S.mono, fontSize: 16, fontWeight: 700, color: it.diasRestantes <= 7 ? COLOR.critico : it.diasRestantes <= 30 ? COLOR.bajo : '#2E2E7F' }}>
                                            {it.diasRestantes}d
                                        </div>
                                        <div style={{ ...S.mono, fontSize: 9, color: '#bbb', textTransform: 'uppercase' }}>para vencer</div>
                                        <div style={{ marginTop: 4 }}>
                                            <span style={S.badge(it.diasRestantes <= 7 ? COLOR.critico : COLOR.bajo)}>
                                                {it.diasRestantes <= 7 ? 'CRÍTICO' : 'ATENCIÓN'}
                                            </span>
                                        </div>
                                    </div>
                                } />
                            ))
                        }
                    </div>
                )}

                {/* Tab 3 — Stock bajo */}
                {tab === 'bajo' && (
                    <div style={S.list}>
                        {configAlertas.length === 0
                            ? <div style={{ padding: 40, textAlign: 'center', color: '#aaa', ...S.mono, fontSize: 12 }}>Configurá umbrales en la pestaña "Configurar" primero</div>
                            : stockBajo.length === 0
                                ? <div style={{ padding: 40, textAlign: 'center', color: '#1E7E34', ...S.mono, fontSize: 12 }}>✓ Todos los artículos por encima de sus umbrales</div>
                                : stockBajo.map(it => (
                                    <AlertRow key={it.c} it={it} right={
                                        <div>
                                            <div style={{ ...S.mono, fontSize: 16, fontWeight: 700, color: COLOR[it.nivel] }}>{it.a}</div>
                                            <div style={{ ...S.mono, fontSize: 9, color: '#bbb', textTransform: 'uppercase' }}>disponible</div>
                                            <div style={{ marginTop: 4, display: 'flex', gap: 4, flexDirection: 'column', alignItems: 'flex-end' }}>
                                                <span style={S.badge(COLOR[it.nivel])}>{it.nivel === 'critico' ? 'CRÍTICO' : 'BAJO'}</span>
                                                <span style={{ ...S.mono, fontSize: 9, color: '#bbb' }}>mín: {it.stock_minimo} / crít: {it.stock_critico}</span>
                                            </div>
                                        </div>
                                    } />
                                ))
                        }
                    </div>
                )}

                {/* Image overlay — al hacer click en una fila */}
                {imgItem && (
                    <div
                        onClick={() => setImgItem(null)}
                        style={{ position: 'absolute', inset: 0, backgroundColor: 'rgba(0,0,0,0.7)', zIndex: 10, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 12 }}
                    >
                        <div onClick={e => e.stopPropagation()} style={{ background: '#FAFAF7', padding: 20, maxWidth: 380, width: '90%', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
                            <ItemImage item={imgItem} alt={imgItem.d} size="modal" />
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 11, color: '#1A1A40', fontWeight: 700, textAlign: 'center' }}>{imgItem.d}</div>
                            <div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 10, color: '#aaa' }}>{imgItem.c}</div>
                            <button onClick={() => setImgItem(null)} style={{ marginTop: 4, background: '#2E2E7F', color: '#fff', border: 'none', padding: '6px 18px', cursor: 'pointer', fontFamily: '"JetBrains Mono", monospace', fontSize: 11 }}>CERRAR</button>
                        </div>
                    </div>
                )}

                {/* Tab 4 — Incompletos */}
                {tab === 'incompletos' && (
                    <div style={S.list}>
                        {/* Subheader Sin foto */}
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 20px 6px', borderBottom: '1px solid #E8E8E4', background: '#F5F5F0' }}>
                            <span style={{ ...S.mono, fontSize: 10, color: '#666', letterSpacing: '0.08em', fontWeight: 700 }}>
                                SIN FOTO — {sinFoto.length} ítem{sinFoto.length !== 1 ? 's' : ''}
                            </span>
                            {sinFoto.length > 0 && (
                                <button
                                    onClick={() => {
                                        const fecha = new Date().toISOString().slice(0, 10);
                                        descargarXLSX(sinFoto.map(it => ({ 'Código': it.c, 'Descripción': it.d, 'Marca': it.m || '', 'Tipo': it.t || '', 'Disponible': it.a })), `sin_foto_${fecha}.xlsx`);
                                    }}
                                    style={{ background: 'transparent', border: '1.5px solid #1E7E34', cursor: 'pointer', padding: '3px 8px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 4, color: '#1E7E34', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                                >
                                    <Download size={11} strokeWidth={2.5} /> XLS
                                </button>
                            )}
                        </div>
                        {sinFoto.length === 0
                            ? <div style={{ padding: '16px 20px', color: '#1E7E34', ...S.mono, fontSize: 11 }}>✓ Todos los ítems tienen foto registrada</div>
                            : sinFoto.map(it => (
                                <AlertRow key={it.c} it={it} right={
                                    <span style={S.badge('#888')}>SIN FOTO</span>
                                } />
                            ))
                        }

                        {/* Subheader Sin marca */}
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 20px 6px', borderBottom: '1px solid #E8E8E4', borderTop: '2px solid #E8E8E4', background: '#F5F5F0' }}>
                            <span style={{ ...S.mono, fontSize: 10, color: '#666', letterSpacing: '0.08em', fontWeight: 700 }}>
                                SIN MARCA — {sinMarca.length} ítem{sinMarca.length !== 1 ? 's' : ''}
                            </span>
                            {sinMarca.length > 0 && (
                                <button
                                    onClick={() => {
                                        const fecha = new Date().toISOString().slice(0, 10);
                                        descargarXLSX(sinMarca.map(it => ({ 'Código': it.c, 'Descripción': it.d, 'Tipo': it.t || '', 'Disponible': it.a })), `sin_marca_${fecha}.xlsx`);
                                    }}
                                    style={{ background: 'transparent', border: '1.5px solid #1E7E34', cursor: 'pointer', padding: '3px 8px', borderRadius: 2, display: 'flex', alignItems: 'center', gap: 4, color: '#1E7E34', fontFamily: '"JetBrains Mono", monospace', fontSize: 10, fontWeight: 700 }}
                                >
                                    <Download size={11} strokeWidth={2.5} /> XLS
                                </button>
                            )}
                        </div>
                        {sinMarca.length === 0
                            ? <div style={{ padding: '16px 20px', color: '#1E7E34', ...S.mono, fontSize: 11 }}>✓ Todos los ítems tienen marca asignada</div>
                            : sinMarca.map(it => (
                                <AlertRow key={it.c} it={it} right={
                                    <span style={S.badge('#D97706')}>SIN MARCA</span>
                                } />
                            ))
                        }
                    </div>
                )}

                {/* Tab 5 — Configurar */}
                {tab === 'config' && (
                    <div style={S.list}>
                        <div style={{ padding: '10px 20px 6px', ...S.mono, fontSize: 10, color: '#999', letterSpacing: '0.06em' }}>
                            STOCK MÍNIMO = alerta naranja · STOCK CRÍTICO = alerta roja · 0 = sin alerta para ese nivel
                        </div>
                        {TIPOS_DISPONIBLES.map(tipo => {
                            const cfg = localConfig[tipo] || { stock_minimo: '', stock_critico: '', notas: '' };
                            const guardado = cfgMap[tipo];
                            return (
                                <div key={tipo} style={{ padding: '14px 20px', borderBottom: '1px solid #E8E8E4' }}>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                                        <span style={{ fontWeight: 700, fontSize: 13, color: '#1A1A40', flex: 1 }}>{tipo}</span>
                                        <span style={{ ...S.mono, fontSize: 10, color: '#aaa' }}>
                                            {catalogo.filter(it => it.t === tipo).length} ítems
                                        </span>
                                        {guardado && (
                                            <button onClick={() => handleDeleteConfig(tipo)} disabled={saving === tipo}
                                                style={{ ...S.mono, fontSize: 10, color: '#E85050', background: 'none', border: '1px solid #E85050', padding: '2px 8px', cursor: 'pointer' }}>
                                                quitar
                                            </button>
                                        )}
                                    </div>
                                    <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                                        <label style={{ ...S.mono, fontSize: 10, color: '#888', whiteSpace: 'nowrap' }}>Mínimo</label>
                                        <input type="number" min="0" value={cfg.stock_minimo ?? ''}
                                            onChange={e => setLocalConfig(prev => ({ ...prev, [tipo]: { ...prev[tipo], stock_minimo: e.target.value } }))}
                                            style={{ width: 70, padding: '5px 8px', border: '1.5px solid #D97706', ...S.mono, fontSize: 12, textAlign: 'center' }}
                                        />
                                        <label style={{ ...S.mono, fontSize: 10, color: '#888', whiteSpace: 'nowrap' }}>Crítico</label>
                                        <input type="number" min="0" value={cfg.stock_critico ?? ''}
                                            onChange={e => setLocalConfig(prev => ({ ...prev, [tipo]: { ...prev[tipo], stock_critico: e.target.value } }))}
                                            style={{ width: 70, padding: '5px 8px', border: '1.5px solid #E85050', ...S.mono, fontSize: 12, textAlign: 'center' }}
                                        />
                                        <button onClick={() => handleSaveConfig(tipo)} disabled={saving === tipo}
                                            style={{ padding: '6px 14px', background: '#2E2E7F', color: '#fff', border: 'none', cursor: 'pointer', ...S.mono, fontSize: 11, fontWeight: 700, letterSpacing: '0.05em', opacity: saving === tipo ? 0.6 : 1 }}>
                                            {saving === tipo ? '...' : 'GUARDAR'}
                                        </button>
                                    </div>
                                    {guardado && (
                                        <div style={{ marginTop: 6, ...S.mono, fontSize: 10, color: '#1E7E34' }}>
                                            ✓ guardado — mín: {guardado.stock_minimo} · crít: {guardado.stock_critico}
                                        </div>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                )}

            </div>
        </div>
    );
}
