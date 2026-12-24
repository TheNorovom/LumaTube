# Backend-прокси для Lumia-клиента (Arch Linux)

Лёгкий HTTP API на стандартной библиотеке Python. Использует `yt-dlp` для
поиска, метаданных и выбора прямого MP4-потока H.264+AAC, который поддерживает
аппаратный декодер Lumia 640 XL. Сам видеопоток проксируется через сервер,
поэтому Lumia обращается только к вашему серверу, а не к youtube.com и
googlevideo.com напрямую.

## Запуск на сервере

```bash
cd backend
python3 -m pip install -r requirements.txt   # если yt-dlp ещё не установлен
export YTF_PROXY_TOKEN='длинный-случайный-токен'
python3 server.py --host 0.0.0.0 --port 8080
```

Если токен не передан через `--token` или `YTF_PROXY_TOKEN`, сервер сам
сгенерирует `secrets.token_hex(32)`, сохранит его в
`~/.config/lumia-youtube/token.txt` (права `0600`) и при следующих перезапусках
будет читать тот же токен из файла. Путь к файлу и сам токен печатаются в консоль
при старте. Адрес и порт также можно задать переменными `YTF_PROXY_HOST` /
`YTF_PROXY_PORT`.

Для запуска после перезагрузки оформите systemd-юнит или используйте ваш текущий
способ запуска служб.

## Аккаунт YouTube и cookies.txt

Для персональной ленты рекомендаций экспортируйте `cookies.txt` из браузера на ПК
и скопируйте файл на сервер в `~/.config/lumia-youtube/cookies.txt` с правами
`0600`, либо отправьте содержимое через `POST /api/account/cookies` из настроек
приложения. Файл автоматически передаётся всем вызовам `yt-dlp` и CLI mux через
`cookiefile` / `--cookies`. Содержимое cookies не печатается в логи и не должно
попадать в Git. `GET /api/account/status` возвращает только статус и путь файла,
`DELETE /api/account/cookies` выполняет выход.

## API

Все эндпоинты, кроме `/api/health`, требуют токен: заголовок `X-Api-Token`
или параметр запроса `?token=` (для `MediaElement`, который не умеет задавать
заголовки).

- `GET /api/health` — проверка доступности без токена.
- `GET /api/status` — проверка токена (`X-Api-Token`).
- `GET /api/account/status` — статус авторизации через cookies.txt;
- `POST /api/account/cookies` — сохранить содержимое cookies.txt (тело запроса);
- `DELETE /api/account/cookies` — удалить cookies.txt и завершить авторизацию;
- `GET /api/recommendations?offset=0&limit=15` — стартовая лента рекомендаций
  с пагинацией и кэшем на 5 минут;
- `GET /api/search?q=...&type=video|channel&offset=0&limit=15` — поиск видео
  или каналов с пагинацией; ответ содержит `results` и `has_more`, выдача
  кэшируется на сервере 5 минут.
- `GET /api/channel?url=<channel-url>&offset=0&limit=15` — видео канала
  с такой же пагинацией.
- `GET /api/channel/info?url=<channel-url>` — название, аватар,
  подписчики (`subscriber_count`) и количество видео канала.
- `GET /api/info?url=<watch-url>` — метаданные ролика, аватар канала, похожие видео
  (без текущего ролика) и топ-комментарии (кэш 5 минут).
- `GET /api/thumb?url=<image-url>&size=low&square=1&token=...` — обложки
  с правильным `Content-Type`; `size=low` подменяет `hqdefault.jpg` на
  `mqdefault.jpg`, `square=1` масштабирует изображение до 176×176.
- `GET /api/stream?url=<watch-url>&quality=240|360|480|720&token=...` —
  MP4 H.264+AAC с `Content-Length` и `Range`. Если комбинированного формата
  нет, сервер вызывает `yt-dlp` с селектором нужного качества и сохраняет
  результат в кэш-файл `/tmp/lumia-yt-cache/`. При ошибке `yt-dlp` сервер
  возвращает JSON `502` с текстом `stderr`;

Пример с Lumia:

```text
http://192.168.0.107:8080/api/search?q=test&token=...
http://192.168.0.107:8080/api/stream?url=...&token=...
```

## Ограничения

- Для Lumia выбираются совместимые потоки: видео `avc1` в MP4 с `fps <= 30`,
  аудио AAC (`aac`/`mp4a`, включая `m4a`).
- Для склейки и постобработки на сервере нужны `yt-dlp` и `ffmpeg`.
- При открытии канала вложенные вкладки `yt-dlp` разворачиваются, и в список
  попадают именно видео, а не другие разделы канала;
- Прямые URL и headers от `yt-dlp` используются при прямом проксировании;
  для mux сервер вызывает `yt-dlp` с готовым селектором формата.
- Склеенные потоки кэшируются как MP4-файлы в `/tmp/lumia-yt-cache/`
  (`-movflags +faststart`) и отдаются с `Content-Length` и поддержкой HTTP
  `Range`; файлы старше 30 минут автоматически удаляются.
- Токен хранится в `LocalSettings` приложения в открытом виде; для сети,
  доступной посторонним, используйте HTTPS на обратном прокси перед backend.
- Работоспособность зависит от того, получается ли `yt-dlp` на вашем сервере
  получить метаданные и прямые URL YouTube в текущих условиях.