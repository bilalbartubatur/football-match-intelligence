# Premier League — korner araştırma raporu

Üretim zamanı (UTC): 2026-12-19 09:42
Lig kapsamı: yalnızca Premier League, 2026/27 sezonu; sonraki 7 gün.
Veri: [open-matchday](https://raw.githubusercontent.com/oladeeayo/open-matchday/master/data/ENG_1_premier-league/results_2627.csv) — ücretsiz, API anahtarsız.
Geçerli geçmiş maç: 150 / ham sonuç satırı: 150.
Sonuç satırı sağlayıcı dağılımı: fixturedl: 150.
Negatif binom aşırı yayılım parametresi (eğitim verisinden): 0.016.

> Önemli: Bu bir araştırma tahminidir. Olasılıklar henüz bağımsız bir test sezonunda kalibre edilmiş değildir. Bu rapor tek başına bahis önerisi veya kârlılık iddiası değildir.

## Önümüzdeki 7 günün fikstür tahminleri

| Tarih | Saat* | Maç | Ev korner | Dep korner | Toplam | 8.5 Üst | 9.5 Üst | 10.5 Üst | 9.5 adil oran** |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 19.12.2026 | 13:30 | Brentford – Newcastle | 5.05 | 4.59 | 9.64 | 61.1% | 49.0% | 37.5% | 2.04 |
| 19.12.2026 | 16:00 | Bournemouth – Coventry | 5.44 | 4.02 | 9.46 | 59.0% | 46.8% | 35.4% | 2.14 |
| 19.12.2026 | 16:00 | Leeds – Fulham | 5.47 | 4.36 | 9.83 | 63.1% | 51.2% | 39.6% | 1.95 |
| 19.12.2026 | 16:00 | Man City – Hull | 6.45 | 4.20 | 10.65 | 71.5% | 60.5% | 49.1% | 1.65 |
| 19.12.2026 | 18:30 | Liverpool – Spurs | 5.71 | 4.81 | 10.52 | 70.3% | 59.2% | 47.7% | 1.69 |
| 20.12.2026 | 15:00 | Brighton – Ipswich | 5.19 | 4.40 | 9.59 | 60.5% | 48.4% | 36.9% | 2.07 |
| 20.12.2026 | 15:00 | Nott'm Forest – Everton | 5.37 | 4.63 | 10.00 | 65.0% | 53.3% | 41.7% | 1.88 |
| 20.12.2026 | 15:00 | Sunderland – Crystal Palace | 5.88 | 3.60 | 9.48 | 59.3% | 47.1% | 35.6% | 2.12 |
| 20.12.2026 | 17:30 | Arsenal – Man Utd | 5.52 | 4.70 | 10.21 | 67.2% | 55.7% | 44.1% | 1.79 |
| 21.12.2026 | 21:00 | Chelsea – Aston Villa | 5.66 | 4.28 | 9.94 | 64.4% | 52.6% | 41.0% | 1.90 |
| 26.12.2026 | 13:30 | Aston Villa – Leeds | 5.57 | 4.05 | 9.62 | 60.9% | 48.8% | 37.3% | 2.05 |
| 26.12.2026 | 16:00 | Everton – Sunderland | 5.94 | 4.03 | 9.97 | 64.7% | 52.9% | 41.3% | 1.89 |
| 26.12.2026 | 16:00 | Fulham – Brighton | 5.26 | 4.15 | 9.41 | 58.5% | 46.3% | 34.8% | 2.16 |
| 26.12.2026 | 16:00 | Ipswich – Brentford | 4.79 | 4.38 | 9.17 | 55.7% | 43.4% | 32.1% | 2.31 |
| 26.12.2026 | 16:00 | Spurs – Bournemouth | 5.65 | 4.18 | 9.83 | 63.2% | 51.3% | 39.7% | 1.95 |
| 26.12.2026 | 18:30 | Hull – Liverpool | 5.06 | 5.00 | 10.07 | 65.7% | 54.0% | 42.4% | 1.85 |
| 26.12.2026 | 21:00 | Newcastle – Man City | 5.46 | 4.47 | 9.93 | 64.3% | 52.5% | 40.9% | 1.91 |

*Kaynak saatleri CET-1 sabit saat standardındadır; resmî başlama saatiyle teyit edilmelidir.
**Adil oran, model olasılığının matematiksel tersidir; bahis marjı ve model belirsizliği hariçtir.

## Geçmişe dönük zaman sıralı test

- Test edilen maç: 120
- Toplam korner MAE: 2.705
- Toplam korner RMSE: 3.481
- Lig ortalaması baseline MAE / RMSE: 2.683 / 3.444
- 9.5 üst Brier skoru: 0.2580 (düşük daha iyi)
- 9.5 üst log loss: 0.7094 (düşük daha iyi)
- Lig ortalaması baseline Brier / Log Loss: 0.2546 / 0.7024
- Gerçekleşen 9.5 üst oranı: 54.2%
- Ortalama tahmin edilen 9.5 üst olasılığı: 47.0%

Bu test aynı sezonun geçmiş maçlarında genişleyen pencereyle yapılır; bağımsız sezon testi yerine geçmez. ROI, CLV ve bookmaker marjı bu veri setinde bulunmadığından hesaplanmaz.

## Veri kalitesi ve kapsam
- Köşe istatistiği bulunan satır: 150 / 150 (100.0%).
- Aynı tarihli maçlar tahmin edilirken o tarihin sonuçları eğitim verisine alınmaz.
- Eksik köşe verisi sıfır kabul edilmez; geçersiz ve yinelenen satırlar dışarıda bırakılır.
- Kaynak verisi günlük yenilenir; canlı skor veya canlı bahis oranı sağlamaz.
- Kaynak dosyasındaki sağlayıcı alanı sonuç satırını belirtir; korner istatistiği için üst veri dokümantasyonundaki ayrı kaynak notları geçerlidir.
- Şut ve isabetli şut alanları kaynakta bulunsa da bu sürümde tahmin modeli olarak kullanılmıyor.
- Kadro, sakatlık, hava, taktik, oran ve kapanış çizgisi verileri henüz entegre değildir.

Veri atfı: [open-matchday](https://github.com/oladeeayo/open-matchday). Kaynağın ticari olmayan kullanım koşullarına tabidir.
