# Guía de Contribución

Repositorio privado — solo colaboradores con acceso pueden contribuir.

---

## Ramas

| Prefijo | Cuándo usarlo |
|---------|---------------|
| `main` | Producción — solo recibe merges aprobados por el líder |
| `dev` | Integración — aquí se unen todos los cambios |
| `feature/nombre` | Nueva funcionalidad |
| `fix/nombre` | Corrección de bug |
| `hotfix/nombre` | Corrección urgente desde main |
| `docs/nombre` | Cambios solo de documentación |

Siempre crea tu rama desde `dev`:

```bash
git checkout dev
git pull origin dev
git checkout -b feature/nombre-descriptivo
```

---

## Commits

Seguimos [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: agregar hook useViajeWebSocket
fix: corregir validación de coordenadas en GPSPingSerializer
docs: actualizar guía de instalación
refactor: simplificar lógica de permisos en ViajeConsumer
chore: actualizar dependencias de requirements.txt
```

---

## Flujo de trabajo

1. Crea tu rama desde `dev`
2. Haz commits siguiendo la convención
3. Abre un Pull Request hacia `dev`
4. Solicita revisión a un colaborador
5. Una vez aprobado, se hace merge

Los merges a `main` los hace únicamente el líder del proyecto.