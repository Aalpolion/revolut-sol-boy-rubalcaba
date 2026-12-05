# Reporte de Limpieza (Fase 1 - Auditoría)

## PROTEGIDO (No se borrará ni modificará)
| Archivo/Carpeta | Razón de Protección |
|---|---|
| `.env` | Contiene credenciales activas e instanciadas (REVOLUT_API_KEY). |
| `state.json` | Contiene el estado del bot (balances y holdings de paper trading/live). |
| `trading_log.txt` | Histórico de operaciones y logs en tiempo real. |
| `config.py`, `main.py`, `backtest.py` | Componentes core del bot. |
| `core/engine.py`, `core/orders.py`, `core/risk.py`, `core/persistence.py`, `core/__init__.py` | Lógica principal del bot. |
| `api/client.py`, `api/signing.py`, `api/__init__.py` | Comunicación activa con Revolut X. |
| `strategies/trend_following.py`, `strategies/base.py`, `strategies/__init__.py` | Estrategia activa. |
| `utils/telegram.py`, `utils/indicators.py`, `utils/__init__.py` | Utilidades activas de notificaciones y cálculo. |
| `dashboard/` | Dashboard web. |
| `private.pem` | Es la clave referenciada actualmente en `.env`. |

## Candidatos a Limpieza (BORRAR o MOVER)

| Archivo / Carpeta | Tipo | Evidencia | Acción Propuesta | Riesgo |
|---|---|---|---|---|
| `__pycache__/`, `*/__pycache__/` | Archivo basura | Archivos compilados automáticamente por Python. | BORRAR | SEGURO |
| `audit_log.py` | Código muerto | Ningún archivo del proyecto lo importa o ejecuta. | MOVER A `_trash_cleanup/` | SEGURO |
| `check_py.py` | Archivo basura | Script temporal de chequeo, sin uso real. | MOVER A `_trash_cleanup/` | SEGURO |
| `strategies/ema_rsi.py` | Estrategia vieja | No importada por `main.py` ni `backtest.py`. | MOVER A `_trash_cleanup/` | SEGURO |
| `strategies/grid_trading.py` | Estrategia vieja | No importada por `main.py` ni `backtest.py`. | MOVER A `_trash_cleanup/` | SEGURO |
| `strategies/sma_crossover.py` | Estrategia vieja | No importada por `main.py` ni `backtest.py`. Solo en test. | MOVER A `_trash_cleanup/` | SEGURO |
| `diagnose_*.py` | Scripts viejos | Scripts de diagnóstico `diagnose_endpoints.py`, `diagnose_final.py`, `diagnose_signature.py` que ya no son parte del core flow. | MOVER A `_trash_cleanup/` | DUDOSO |
| `test_*.py` | Tests ad-hoc | Tests como `test_client.py`, `test_risk.py`, `test_ticker.py`, etc., útiles pero no esenciales para producción. | MOVER A `_trash_cleanup/` | DUDOSO |
| `public.pem`, `revolut_*.pem` | Claves obsoletas / duplicadas | `.env` apunta explícitamente a `private.pem`. El resto parecen sobrantes. | MOVER A `_trash_cleanup/` | DUDOSO |
| `utils/generate_keys.py` | Script sin referencias | Script para generar claves, no llamado dinámicamente. | MOVER A `_trash_cleanup/` | DUDOSO |

## Revisión de Dependencias (`requirements.txt`)
Las siguientes dependencias podrían no estar en uso o ser indirectas:
* `numpy` (Instalada indirectamente por pandas, no hay `import numpy` en el código).
* `pynacl` (No hay import explícito en los scripts).
* **Acción propuesta:** Dejarlas por el momento, no desinstalar para evitar romper `pandas` u otras sub-dependencias.
