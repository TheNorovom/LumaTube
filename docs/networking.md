# Сетевой компонент и ограничения

## Реализовано в APPX

`AppNetworkTransport` использует `Windows.Web.Http.HttpClient` из Windows Runtime. Приложение само выполняет свои HTTPS-запросы через системный сетевой стек. Для этого в манифесте объявлен `internetClient`.

Компонент:

- не устанавливает VPN-клиент;
- не меняет системные DNS;
- не перехватывает трафик других приложений;
- не использует WebView;
- не претендует на доступ к IP- или TCP-заголовкам.

Это собственный сетевой транспорт приложения, но не packet-level транспорт.

## Почему raw TCP/IP в обычном APPX невозможен

UWP AppContainer предоставляет потоковые сокеты и HTTP API, а не сырые IP-пакеты. `StreamSocket` подключается к endpoint и обменивается данными; он не раскрывает TCP-заголовки для изменения или фильтрации. Нативные ARMv7-библиотеки не снимают ограничения AppContainer. Interop Unlock не превращает packaged UWP в полноправный kernel/Win32 процесс и не добавляет raw socket API.

Поэтому следующие механизмы не реализуются и не выдаются за работающие:

- raw sockets и доступ к IP/TCP header;
- iptables/nftables/WinDivert/Npcap внутри APPX;
- netsh или изменение системных DNS;
- перехват трафика других приложений;
- обход AppContainer через Interop Unlock.

Присланная строка

```text
-d1 -d3+s -s6+s -d9+s -s12+s -d15+s -s20+s -d25+s -s30+s -d35+s -r1+s -S -a1 -As -d1 -d3+s -s6+s -d9+s -s12+s -d15+s -s20+s -d25+s -s30+s -d35+s -S -a1
```

не является известным синтаксисом Windows UWP, WinSock, WFP или стандартной команды Windows 10 Mobile. Без названия программы, формального синтаксиса и семантики её нельзя безопасно интерпретировать или включить в нативную библиотеку. Она не применяется.

## Минимальный отдельный системный компонент

Если действительно необходим packet-level доступ только к сокетам этого приложения, потребуется отдельный signed ARM-компонент вне APPX: WFP filter driver и user-mode service с явной привязкой к AppContainer SID приложения. На Windows 10 Mobile 1703 его установка может потребовать test signing/interop unlock и отдельного допуска. Такой компонент в репозитории не реализован и на Lumia не проверен; он не является частью текущего APPX.

## YouTube API

[YouTube Data API v3](https://developers.google.com/youtube/v3/docs) — официальный интерфейс для метаданных и управления ресурсами, но он требует credentials и не покрывает все запрошенные функции. В частности, он не возвращает готовые URL для воспроизводимых видеопотоков и не даёт бесплатного доступа ко всей истории, подпискам и избранному пользователя. Unofficial Innertube/scraping не используется без отдельного решения о совместимости, стабильности и правилах сервиса.

## Источники платформенных ограничений

- [Choose a UWP version](https://learn.microsoft.com/en-us/windows/uwp/updates-and-versions/choose-a-uwp-version) — target/min version и поддержка build 15063.
- [Visual Studio 2017 15.1 release notes](https://learn.microsoft.com/en-us/visualstudio/releases/2017/vs2017-relnotes-v15.1) — Creators Update SDK в UWP workload.
- [Windows SDK downloads archive](https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads-archive) — архивный SDK `10.0.15063.468`.
- [Sockets](https://learn.microsoft.com/en-us/windows/uwp/networking/sockets) — capabilities и потоковая модель `StreamSocket`.
- [App capability declarations](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/app-capability-declarations) — модель AppContainer и capabilities.
