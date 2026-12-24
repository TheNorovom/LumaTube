# YouTube Client for Windows 10 Mobile

Нативный UWP-проект для Microsoft Lumia 640 XL, Windows 10 Mobile 1703 (build 15063), ARMv7. Веб-просмотр, Electron и React Native не используются.

> Proof of Concept, собранный с помощью ИИ под личное использование на Microsoft Lumia 640 XL (Windows 10 Mobile 1703).
> Проект распространяется по принципу «как есть» (as-is) под лицензией **GNU GPL v3**. Архитектура и код открыты для энтузиастов.
>
> Proof of Concept, built with AI for personal use on the Microsoft Lumia 640 XL (Windows 10 Mobile 1703).
> The project is provided «as is» under the **GNU GPL v3** license. The architecture and code are open to enthusiasts.

![Build ARM APPX](https://github.com/TheNorovom/youtube-client/actions/workflows/build.yml/badge.svg)

## Текущий статус

Реализованы milestones 1–3:

- решение и приложение с `TargetPlatformVersion` и `TargetPlatformMinVersion` `10.0.15063.0`;
- конфигурации `Debug|ARM` и `Release|ARM` с .NET Native;
- нативная тёмная XAML-оболочка без WebView;
- собственный HTTPS-транспорт на `Windows.Web.Http.HttpClient` для общения с сервером-прокси и проверка соединения;
- манифест только для `Windows.Mobile` с capability `internetClient`;
- GitHub Actions на `windows-2022`, устанавливающий VS2017 Build Tools и Windows 10 SDK `10.0.15063.468`, собирающий оба APPX и проверяющий манифест и подпись;
- статические проверки target/min-версии, ARM и отсутствия WebView;
- backend-прокси на Python для Arch Linux, экран настроек сервера, поиск видео с лентой результатов и воспроизведение через `MediaElement` (`PlayerPage`) — детали в разделе «Сервер-прокси и поиск (milestone 3)».

По-прежнему не реализованы каналы, подписки, избранное и история. Полный Fluent Design для build 15063 также не заявлен: интерфейс использует компактные элементы Windows 10 Mobile с тёмной темой. Установка backend и воспроизведение на реальном Lumia в песочнице не выполнялись.

## Архитектура

```text
/
├── src/
│   └── YouTubeClient/
│       ├── Networking/AppNetworkTransport.cs
│       ├── App.xaml(.cs)
│       ├── MainPage.xaml(.cs)
│       ├── Package.appxmanifest
│       ├── Properties/
│       └── Assets/
├── tests/test_project.py
├── scripts/verify_appx.ps1
├── docs/networking.md
├── .github/workflows/build.yml
└── YouTubeClient.sln
```

UI, сетевой транспорт и манифест разделены по файлам. Дополнительные класс-библиотеки и абстракции не добавлены до появления реальной функциональности.

## Сборка через GitHub Actions

Workflow запускается при push в `main`, pull request и вручную. Он:

1. устанавливает Visual Studio 2017 Build Tools с UWP- и ARM-инструментами;
2. устанавливает архивный Windows 10 SDK `10.0.15063.468` с UWP managed/native и SigningTools;
3. восстанавливает `Microsoft.NETCore.UniversalWindowsPlatform` через NuGet;
4. создаёт временный self-signed сертификат только для CI-подписи;
5. собирает ARM Debug и Release в APPX;
6. проверяет наличие `AppxManifest.xml` и `AppxSignature.p7x` и целевую семейство `Windows.Mobile 15063`;
7. публикует artifacts `youtube-client-arm-debug` и `youtube-client-arm-release`.

Artifact содержит основной `.appx`, соответствующий открытый `.cer` и ARM framework-зависимости в `Dependencies/ARM`. Self-signed сертификат CI не заменяет Store-подпись и меняется при каждом запуске.

## Локальные зависимости

- Windows 10 с Visual Studio 2017 15.9 и workload Universal Windows Platform;
- Windows 10 SDK `10.0.15063.468` — не более новый SDK как целевая версия;
- NuGet и MSBuild 15.0;
- Python 3 только для статических проверок.

Локальная сборка требует указать существующий PFX и его пароль через `PackageCertificateKeyFile`, `PackageCertificatePassword` и `PackageCertificateThumbprint`. Приватный ключ в репозиторий не добавляется.

## Установка на Lumia 640 XL

1. Скачать ARM Release APPX, `.cer` и папку `Dependencies/ARM` из artifact последнего успешного workflow.
2. Установить `.cer` в доверенные корневые сертификаты устройства и включить developer sideloading. Конкретные шаги зависят от разблокировки Windows 10 Mobile 1703 на устройстве.
3. Если framework-пакеты ещё не установлены, сначала установить `.appx` из `Dependencies/ARM`, затем основной APPX через проводник или `WinAppDeployCmd`.
4. Проверить, что устройство имеет Windows 10 Mobile build 15063 и ARM32. x86/x64/ARM64 APPX для Lumia не подходят.

Без доверенного сертификата и developer unlock установка self-signed APPX невозможна. Фактическая установка на Lumia пока не проверена.

## Ограничения YouTube

Официальный YouTube Data API v3 требует credentials и не предоставляет бесплатно все запрошенные функции. Он не даёт произвольную главную ленту, полную историю, избранное и готовые URL воспроизводимых потоков. Поэтому unofficial Innertube/scraping не добавлен, а недостающие функции не замаскированы заглушками. Подробности и статус сетевого компонента — в [networking.md](docs/networking.md).

## Дальнейшие этапы

- Этап 3: официальный API с явной конфигурацией credentials, нативные списки и детальный экран; воспроизведение только после проверки юридически и технически доступного потока.
- Этап 4: документированное отделение сырого трафика от APPX; текущая строка конфигурации не применяется без формального описания.
- Этап 5: измерение памяти и сети на реальном Lumia перед оптимизацией.

## Сервер-прокси и поиск (milestone 3)

- `backend/` — лёгкий Python API для Arch Linux: поиск через `yt-dlp`,
  метаданные роликов и проксирование MP4 H.264+AAC с токеном и поддержкой
  Range. Запуск и эндпоинты описаны в `backend/README.md`.
- UWP-клиент общается только с этим сервером: экран настроек (адрес, порт,
  токен в `LocalSettings`), поиск с лентой результатов и воспроизведение
  через нативный `MediaElement` (`PlayerPage`).
- Логика проверена юнит-тестами с моками `yt-dlp` и локальным upstream;
  установка backend и воспроизведение на реальном Lumia в песочнице не
  выполняются.
