# Ekşi Sözlük → Discord Takip Botu

Belirtilen Ekşi Sözlük başlığına eklenen yeni entry'leri tam metinleriyle Discord kanalına gönderir.

Varsayılan başlık:

- **öğrenildiğinde ufku iki katına çıkaran şeyler** (`2593151`)
- https://eksisozluk.com/ogrenildiginde-ufku-iki-katina-cikaran-seyler--2593151

## Nasıl çalışır?

- GitHub Actions üzerinde 15 dakikada bir çalışır.
- `eksiapi` kütüphanesiyle başlığın son sayfasını okur.
- `state.json` içindeki son entry ID'sinden daha büyük ID'ye sahip entry'leri Discord webhook'una embed olarak gönderir.
- Entry metni uzunsa birden fazla mesaja böler; metnin tamamı görünür.
- Bilgisayarın kapalı olması gerekmez.

## Discord webhook oluşturma

1. Discord'da ilgili kanalın ayarlarına gir.
2. **Entegrasyonlar → Webhook'lar → Yeni Webhook**.
3. Kanala bir isim ver (ör. `Ekşi Sözlük`) ve URL'yi kopyala.
4. Bu URL'yi kimseyle paylaşma.

## GitHub kurulumu

1. GitHub'da **private** (veya public) yeni bir repo oluştur.
2. Bu klasördeki dosyaları repoya yükle:
   - `monitor.py`
   - `requirements.txt`
   - `state.json`
   - `.github/workflows/monitor.yml`
3. Repo ayarlarında **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `DISCORD_WEBHOOK_URL`
   - Secret: Discord webhook URL'n
4. **Actions** sekmesine git; workflow'u bir kez **Run workflow** ile elle çalıştır.
   - İlk çalıştırma `state.json` içine son entry ID'sini kaydeder ve Discord'a "Takip başladı" mesajı gönderir.
   - Sonraki çalışmalar yalnızca yeni entry'leri gönderir.
5. Workflow'u açıp **Enable workflow** gerekirse etkinleştir.

> Not: Private repolarda ücretsiz GitHub Actions dakikaları aylık 2.000 dakikadır. 15 dakikalık kontrol genelde bu limite uyar. Public repoda dakika sınırı yoktur.

## Yerelde test

```powershell
py -3 -m pip install -r requirements.txt
py -3 monitor.py --dry-run
```

`--dry-run` Discord'a bir şey göndermez; son entry'leri gösterir.

İlk kurulumda Discord'a "Takip başladı" mesajı göndermek istemiyorsan workflow'u çalıştırmadan önce:

```powershell
py -3 monitor.py --seed
```

Bu komut `state.json` içine son entry ID'sini yazar ve hiçbir şey göndermez. Sonra `state.json` dosyasını repoya commit et.

## Sınırlar / uyarılar

- `eksiapi` resmi olmayan bir Ekşi Sözlük mobil API istemcisidir; site tarafında değişiklik olursa bozulabilir.
- Site kullanım şartlarına ve bot kurallarına uymak kullanıcının sorumluluğundadır. Çok sık istek atmamak için 15 dakikalık aralık seçilmiştir.
- Discord webhook URL'sini koda yazma; yalnızca GitHub Secret olarak sakla.
- Entry metinleri Discord'un embed karakter sınırına göre otomatik bölünür.
- GitHub Actions zamanlaması birkaç dakika gecikebilir; bu normaldir.
