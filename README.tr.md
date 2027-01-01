# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows | Linux](https://img.shields.io/badge/platform-Windows%2010%2F11%20%7C%20Linux-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-10b981)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

[English](README.md) | Türkçe | [简体中文](README.zh-CN.md)

**Modern TUI CLI, yerel Web Paneli, SQLite geçmişi ve canlı kesinti izleyicisiyle sıfır bağımlılıklı Wi-Fi ve ev ağı darboğaz tanılama aracı.**

NetPulse, internetinizin *nerede* yavaşladığını tespit eder: Wi-Fi radyo/bağlantı sınırları, çakışan RF kanalları, yerel yönlendirici gecikme sıçramaları, çift yönlü (indirme/yükleme) bufferbloat, CGNAT / Çift NAT, Path MTU parçalanması, ISS yönlendirme atlamaları, DNS yönlendirme (NXDOMAIN hijacking), çoklu akış hız limitleri ve arka plan uygulamalarını yalnızca **Python standart kütüphanesi** ile analiz eder.

![NetPulse v0.2.0 Web Paneli](docs/screenshots/dashboard.png)

---

## Öne Çıkan Yenilikler (v0.2.0)

- **%100 Sıfır Bağımlılık** — Python 3.10+ stdlib + saf HTML/CSS/JS/SVG. npm, Electron veya CDN yok.
- **Profesyonel Web Paneli** — 3 görünüm (**Tanılama**, **Canlı İzleme**, **Geçmiş**), Koyu/Açık tema, **EN / TR / 中文** dil değiştirici, etkileşimli SVG grafikler ve tek tıkla **Gizle (Redact)** gizlilik modu.
- **4 Düğümlü Ağ Yolu & Kullanım Uygunluğu** — `Bu PC ──▶ Modem/Router ──▶ ISS / NAT ──▶ İnternet & DNS` zincirini çizer; **Oyun**, **Görüntülü Arama**, **4K Video** ve **Bulut/Geliştirme** için puanlama üretir.
- **Çift Yönlü Bufferbloat + Kaynak Tespiti + SQM Hesaplayıcı** — Boşta / **İndirme** / **Yükleme** gecikmelerini hem yönlendirici hem `1.1.1.1` üzerinde ölçer, sorunun Wi-Fi'den mi ISS'den mi kaynaklandığını belirtir ve `%90` SQM hız sınırlarını önerir.
- **Gerçek RF Kanal Spektrum SVG** — 2.4 / 5 / 6 GHz kanallarını bant genişliği ve RSSI (dBm) eğrileriyle çizer; çoklu adaptör ve 6 GHz bant hatalarını düzeltir.
- **IPv6, CGNAT, Çift NAT & Path MTU (`net_env`)** — Çift yığın IPv6 erişimi, `100.64.0.0/10` CGNAT, Çift NAT ve MTU sorunlarını saptar.
- **Türkçe Windows Desteği** — İngilizce, **Türkçe (`cp1254`/`cp857`)** ve Çince Windows CLI çıktılarını sorunsuz ayrıştırır.
- **SQLite Geçmişi & Önce/Sonra Kıyaslama** — Sonuçları `~/.netpulse/history.db` içinde saklar; bir testi sabitleyerek ayar değişikliklerinin etkisini ölçebilirsiniz.
- **Canlı Kesinti İzleyici (`netpulse watch`)** — Mikro kesintileri ve gecikme patlamalarını otomatik kaydeder.

---

## Kurulum & Kullanım

```powershell
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .

# Tam 10 modül denetimi (paralel aşamalı)
netpulse run

# Profiller: full | quick | gaming | wifi | isp
netpulse run --profile gaming
netpulse run --profile isp --isp-ticket rapor.txt

# Gizlilik maskelemesiyle HTML rapor
netpulse run --quick --redact --html rapor.html

# Canlı kesinti ve gecikme izleme
netpulse watch --target 1.1.1.1 --interval 1

# Yerel Web Paneli (http://127.0.0.1:8765)
netpulse ui
```

---

## Lisans

MIT Lisansı — ayrıntılar için [LICENSE](LICENSE).
