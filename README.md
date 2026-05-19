# Agenda IA 🗂️

App web de gestión de agenda con IA (Claude). Guarda tus pendientes con lenguaje natural.

## Stack
- Python + Flask
- SQLite (base de datos local)
- API de Anthropic (Claude Sonnet)
- Gunicorn (servidor de producción)

---

## Despliegue en Railway (gratis)

### Paso 1 — Sube el código a GitHub
```bash
git init
git add .
git commit -m "primer commit"
# Crea un repo en github.com y luego:
git remote add origin https://github.com/TU_USUARIO/agenda-ia.git
git push -u origin main
```

### Paso 2 — Despliega en Railway
1. Ve a https://railway.app y crea una cuenta (gratis)
2. Haz clic en **"New Project"**
3. Elige **"Deploy from GitHub repo"**
4. Selecciona tu repositorio `agenda-ia`
5. Railway detecta automáticamente que es Python

### Paso 3 — Agrega tu API Key
En Railway, ve a tu proyecto → **Variables** → agrega:
```
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxxxxx
```

### Paso 4 — Genera la URL pública
En Railway → **Settings** → **Networking** → **Generate Domain**

¡Listo! Tu app estará en `https://agenda-ia-xxxx.railway.app`

---

## Correr localmente (para probar)
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxxxxx
python app.py
# Abre http://localhost:5000
```

---

## Uso
- Escribe pendientes en lenguaje natural: *"reunión con el cliente el viernes, urgente"*
- Pregunta sobre tu agenda: *"¿qué tengo hoy?"*, *"¿qué está vencido?"*
- Marca tareas como completadas haciendo clic en el círculo
- Elimina tareas con el ícono de basura
- Filtra por prioridad, fecha o estado

---

## Notas
- La base de datos SQLite persiste en Railway (no se borra entre deploys)
- El historial de chat se guarda para que la IA tenga contexto
- Si quieres persistencia más robusta en producción, puedes migrar a PostgreSQL (Railway lo ofrece gratis también)
