# Buscador de Actas

**Proyecto final de Desarrollo de Sistemas IV**  
Universidad de Sonora · Ingeniería en Sistemas de Información · Grupo 1 · 2026-2  
Docente: Federico Miguel Cirett Galan

Aplicación local en Flask para recopilar PDFs de páginas web, guardar su texto en SQLite y buscar frases con tolerancia a errores tipográficos. La fuente inicial es [Acuerdos de la Facultad Interdisciplinaria de Ingeniería](https://fi-ing.unison.mx/actas/).

## Requisitos

- Python 3.10 o posterior.
- Conexión a Internet para recopilar páginas y descargar PDFs.

## Instalación y ejecución

En Windows PowerShell, desde la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Abre <http://127.0.0.1:5000>. La aplicación crea `data/actas.db` y `storage/pdfs/` al iniciar; esos datos se mantienen localmente y no se incluyen en Git.

## Uso

1. En **Fuentes registradas**, agrega la URL de una página pública que enlace a actas en PDF. Se guarda en SQLite para siguientes ejecuciones. Puedes eliminar una fuente con el botón **Eliminar**.
2. Presiona **Recopilar PDFs**. El rastreador sigue páginas del mismo dominio que parezcan relacionadas con actas, acuerdos, sesiones, consejo/colegio o años, hasta 60 páginas y 4 niveles por fuente. Espera 0.8 segundos entre solicitudes.
3. Presiona **Indexar PDFs pendientes** para extraer y guardar el texto página por página.
4. Busca una frase en el cuadro superior. Los resultados incluyen el título del enlace, fragmento contextual, página, similitud y URL original del PDF.

Se puede repetir la recopilación: un PDF cuyo URL ya esté registrado y exista en la carpeta local se omite. Los nombres repetidos se resuelven agregando un identificador derivado del URL; los archivos existentes nunca se sobrescriben. Los errores de páginas, descargas y extracción se reportan sin cancelar el resto del trabajo.

## Almacenamiento

SQLite mantiene las URLs de origen, los PDFs descargados y sus metadatos (URL del PDF, texto del enlace, nombre original, ruta local y SHA-256). La tabla de páginas guarda tanto el texto extraído como su versión normalizada. Un PDF que no contiene texto extraíble queda marcado y aparece en la interfaz para reportarlo. No se incluye OCR.

## Criterio de búsqueda

El texto se compara en minúsculas, sin acentos y con signos convertidos a espacios. Para cada página, se compara la consulta con ventanas de palabras cercanas usando `Levenshtein.ratio`; el puntaje de la mejor ventana es la relevancia. Se muestran coincidencias con puntaje mínimo de **62%**, una por documento, ordenadas de mayor a menor. El fragmento conserva el texto original y hasta 180 caracteres de contexto a cada lado.

## Limitaciones conocidas

- El rastreo está limitado a 60 páginas y 4 niveles por URL de origen para evitar ciclos o salidas del sitio.
- Solo sigue páginas del mismo host que parezcan pertinentes; los enlaces PDF pueden apuntar a otro host.
- PDFs escaneados que no contienen una capa de texto requieren OCR, que no está incluido.
- La interfaz requiere conexión para cargar Bootstrap desde CDN.

## Pruebas

```powershell
python -m unittest discover -s tests
```

## Autoría y agradecimientos

Proyecto desarrollado individualmente por **Ahumada Quiñonez Hector Paul**.

## Relación con el curso

El proyecto reúne varios de los temas y ejercicios trabajados durante el semestre: programas de consola y manejo de archivos de texto; organización del código y programación orientada a objetos; scraping de páginas web; extracción de texto de PDFs e indexación; persistencia y consultas con SQLite; y una aplicación web con Flask, plantillas HTML, CSS y Bootstrap. Estos temas se practicaron en ejercicios como Hangman, Athletes, TicTacToe, Dollar Exchange, PDF Extractor, Book Indexing y las aplicaciones de películas.

La aplicación final integra esos aprendizajes en un flujo: registrar fuentes, localizar y descargar actas, guardar su contenido en la base de datos y buscar coincidencias desde el navegador.

Gracias al profesor **Federico Miguel Cirett Galan** por su apoyo y orientación durante el semestre.
