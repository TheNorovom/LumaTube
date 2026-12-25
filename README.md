# LumaTube

Версия пакета: **1.3.0.0**.

Нативный UWP-клиент YouTube для Microsoft Lumia 640 XL, Windows 10 Mobile 1703 (build 15063), ARMv7. Веб-просмотр, Electron и React Native не используются.

> Proof of Concept, собранный с помощью ИИ под личное использование на Microsoft Lumia 640 XL (Windows 10 Mobile 1703).
> Проект распространяется по принципу «как есть» (as-is) под лицензией **GNU GPL v3**. Архитектура и код открыты для энтузиастов.
>
> Proof of Concept, built with AI for personal use on the Microsoft Lumia 640 XL (Windows 10 Mobile 1703).
> The project is provided «as is» under the **GNU GPL v3** license. The architecture and code are open to enthusiasts.

![Build ARM APPX](https://github.com/TheNorovom/youtube-client/actions/workflows/build.yml/badge.svg)

## Клиент-серверная архитектура

LumaTube состоит из двух частей, которые работают вместе:

- **`backend/` — Python API для Arch Linux.** Использует `yt-dlp` для поиска видео и каналов, метаданных и прямого скачивания MP4 H.264+AAC. Если комбинированного формата для нужного качества нет, `yt-dlp` сам выбирает раздельные потоки и склеивает их в кэш-файл MP4 с `faststart`. Поток и обложки проксируются через сервер с токеном и поддержкой HTTP `Range`.
- **`src/YouTubeClient/` — нативный UWP-клиент.** Экран настроек (адрес сервера, порт, токен, режим 3G), поиск видео и каналов с бесконечной подгрузкой, страница канала и `PlayerPage` на базе нативного `MediaElement` с выбором качества (стабильно `360p`; другие качества ограничены).

Клиент на Lumia общается только с вашим backend-сервером: напрямую обращаться к youtube.com, googlevideo.com и i.ytimg.com с телефона не требуется.

## Текущий статус

Реализовано:

- нативная тёмная XAML-оболочка UWP без WebView, target/min version `10.0.15063.0`, конфигурации `Debug|ARM` и `Release|ARM` с .NET Native;
- экран настроек сервера: адрес, порт, токен и режим 3G, сохранение в `LocalSettings` и проверка соединения;
- популярная лента (trending) и поиск видео и каналов с пагинацией и бесконечной подгрузкой при пролистывании;
- страница канала со списком его видео;
- локальная история просмотров (до 50 записей в `history.json`) с повторным запуском;
- воспроизведение через `MediaElement` с транспортными контролами, выбором качества (стабильно `360p`; другие качества ограничены) и понятными ошибками при `MediaFailed`;
- страница просмотра в стиле мобильного YouTube: лайки/дизлайки только локально с сохранением в `LocalSettings`, копирование ссылки, аватар и подписчики канала, вкладки «Похожие» и «Комментарии»;
- компактный Metro UI: чёрный фон, красный акцент, квадратные превью 88×88 и белые плашки длительности;
- обложки видео и каналов через прокси `/api/thumb`, в том числе компактный вариант для режима 3G;
- Python backend с токеном (автогенерация и сохранение в `~/.config/lumia-youtube/token.txt`), кэшем прямых URL и кэшем склеенных MP4-файлов;
- GitHub Actions: сборка ARM Debug и Release APPX, проверка манифеста и подписи, публикация artifacts.

По сообщениям о тестировании на Microsoft Lumia 640 XL (Windows 10 Mobile 1703, build 15063) в связке с сервером на Arch Linux. Ограничения воспроизведения описаны в разделе «Известные ограничения (тест на Lumia 640 XL)».
Серверные подписки и избранное не реализованы; состояние подписки и реакций хранится локально.

## Архитектура

```text
/
├── backend/
│   ├── server.py              # HTTP API, прокси потока/обложек, кэши, токен
│   ├── youtube_backend.py     # yt-dlp: поиск, метаданные, выбор форматов
│   ├── requirements.txt
│   └── README.md
├── src/
│   └── YouTubeClient/
│       ├── App.xaml(.cs)
│       ├── MainPage.xaml(.cs)       # поиск видео/каналов, бесконечная лента
│       ├── SettingsPage.xaml(.cs)   # сервер, порт, токен, режим 3G
│       ├── PlayerPage.xaml(.cs)     # MediaElement, качество, ошибки
│       ├── ChannelPage.xaml(.cs)    # видео выбранного канала
│       ├── HistoryPage.xaml(.cs)    # локальная история просмотров
│       ├── Package.appxmanifest
│       ├── YouTubeClient.csproj
│       ├── project.json
│       ├── Models/
│       │   ├── ServerSettings.cs
│       │   ├── VideoItem.cs
│       │   ├── ChannelItem.cs
│       │   ├── SearchPage.cs
│       │   └── VideoInfo.cs
│       ├── Networking/
│       │   └── AppNetworkTransport.cs
│       ├── Services/
│       │   ├── YouTubeApiClient.cs
│       │   ├── VisualTree.cs
│       │   └── HistoryStore.cs
│       ├── Properties/
│       └── Assets/
├── tests/
│   ├── test_project.py
│   └── test_backend.py
├── scripts/verify_appx.ps1
├── docs/networking.md
├── .github/workflows/build.yml
├── YouTubeClient.sln
├── LICENSE
└── README.md
```

UI, сетевой транспорт, модели и backend разделены по файлам. Клиент использует только HTTP API backend; прямого доступа к YouTube из APPX нет.

## Сервер-прокси (backend)

Backend написан на стандартной библиотеке Python и использует `yt-dlp`; для склейки раздельных потоков необходим `ffmpeg`.

Для безопасности запускайте backend внутри домашней локальной сети или через личный VPN (например, WireGuard), чтобы посторонние не нагружали сервер через `yt-dlp`.

### cookies.txt на сервере

`cookies.txt` используется исключительно для обхода антибот-проверок YouTube («Sign in to confirm you’re not a bot») и доступа к видео с возрастными ограничениями при поиске и воспроизведении. Файл устанавливается вручную на сервере; мобильное приложение только показывает его статус.

1. На ПК откройте браузер в режиме Инкогнито и войдите в YouTube.
2. Экспортируйте cookies в формате Netscape с помощью менеджера cookies браузера или расширения и сохраните файл как `cookies.txt`.
3. Закройте вкладку Инкогнито, не нажимая «Выйти» из аккаунта YouTube, чтобы не спровоцировать ротацию токенов.
4. Скопируйте файл на сервер:

   ```bash
   mkdir -p ~/.config/lumia-youtube
   cp ~/Downloads/cookies.txt ~/.config/lumia-youtube/cookies.txt
   chmod 600 ~/.config/lumia-youtube/cookies.txt
   sudo systemctl restart lumatube
   ```

5. Проверьте статус через `GET /api/account/status` с токеном. Не публикуйте содержимое файла и не добавляйте его в Git.

Основные эндпоинты (токен через `X-Api-Token` или `?token=`):

- `GET /api/recommendations?offset=0&limit=15` — популярная лента (trending);
- `GET /api/search?q=...&type=video|channel&offset=0&limit=15` — поиск с пагинацией;
- `GET /api/channel?url=...&offset=0&limit=15` — видео канала с пагинацией;
- `GET /api/channel/info?url=...` — название, аватар, подписчики и количество видео канала;
- `GET /api/info?url=...` — метаданные ролика, аватар канала, похожие видео и комментарии;
- `GET /api/account/status` — наличие `cookies.txt` на сервере;
- `POST /api/account/cookies` — сохранить cookies.txt на сервере;
- `DELETE /api/account/cookies` — удалить cookies.txt;
- `GET /api/stream?url=...&quality=360&token=...` — стабильный MP4 H.264+AAC с `Range`;
- `GET /api/thumb?url=...&size=low&square=1&token=...` — обложки; `square=1`
  масштабирует превью до точного квадрата 176×176;

Подробный запуск на Arch Linux: [backend/README.md](backend/README.md). Если токен не задан, он автоматически генерируется и сохраняется в `~/.config/lumia-youtube/token.txt`.

## Сборка через GitHub Actions

Workflow запускается при push в `main`, pull request и вручную. Он:

1. устанавливает Visual Studio 2017 Build Tools с UWP- и ARM-инструментами;
2. устанавливает архивный Windows 10 SDK `10.0.15063.468` с UWP managed/native и SigningTools;
3. запускает юнит-тесты (`python -m unittest discover -s tests`);
4. восстанавливает `Microsoft.NETCore.UniversalWindowsPlatform` через NuGet;
5. создаёт временный self-signed сертификат только для CI-подписи;
6. собирает ARM Debug и Release в APPX;
7. проверяет наличие `AppxManifest.xml` и `AppxSignature.p7x` и целевую семейство `Windows.Mobile 15063`;
8. публикует artifacts `youtube-client-arm-debug` и `youtube-client-arm-release`.

Artifact содержит основной `.appx`, соответствующий открытый `.cer` и ARM framework-зависимости в `Dependencies/ARM`. Self-signed сертификат CI не заменяет Store-подпись и меняется при каждом запуске.

## Локальные зависимости

- Windows 10 с Visual Studio 2017 15.9 и workload Universal Windows Platform;
- Windows 10 SDK `10.0.15063.468` — не более новый SDK как целевая версия;
- NuGet и MSBuild 15.0;
- Python 3 для юнит-тестов; для backend нужны `yt-dlp` и `ffmpeg`.

Локальная сборка требует указать существующий PFX и его пароль через `PackageCertificateKeyFile`, `PackageCertificatePassword` и `PackageCertificateThumbprint`. Приватный ключ в репозиторий не добавляется.

## Установка на Lumia 640 XL

1. Скачать ARM Release APPX, `.cer` и папку `Dependencies/ARM` из artifact последнего успешного workflow.
2. Установить `.cer` в доверенные корневые сертификаты устройства и включить developer sideloading. Конкретные шаги зависят от разблокировки Windows 10 Mobile 1703 на устройстве.
3. Если framework-пакеты ещё не установлены, сначала установить `.appx` из `Dependencies/ARM`, затем основной APPX через проводник или `WinAppDeployCmd`.
4. Указать в настройках приложения адрес и порт backend-сервера и токен.
5. Проверить, что устройство имеет Windows 10 Mobile build 15063 и ARM32. x86/x64/ARM64 APPX для Lumia не подходят.

По сообщениям о тестировании на Microsoft Lumia 640 XL (Windows 10 Mobile 1703, build 15063) в связке с сервером на Arch Linux. Ограничения воспроизведения описаны в разделе «Известные ограничения (тест на Lumia 640 XL)».

Без доверенного сертификата и developer unlock установка self-signed APPX невозможна.

## Известные ограничения (тест на Lumia 640 XL)

По сообщениям о тестировании на Microsoft Lumia 640 XL (Windows 10 Mobile 1703):

- Персональные рекомендации YouTube, облачная история просмотров, синхронизация статуса подписок и отправка лайков на серверы YouTube не поддерживаются. Кнопки «Подписаться» и «Нравится» работают только локально в интерфейсе клиента.
- Стабильно воспроизводится только качество `360p` и аудио-поток. Качества `144p`, `240p`, `480p` и `720p` на данный момент не поддерживаются/недоступны.

## Планы

- серверные подписки и избранное;
- полировка интерфейса под Metro / Windows 10 Mobile;
