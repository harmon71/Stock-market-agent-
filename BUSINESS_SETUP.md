# TikViral Pro — Business Setup Guide

## What Was Built

A complete SaaS monetization layer on top of the TikTok viral video editor.

### Business Model

| Plan | Price | Limit |
|------|-------|-------|
| Starter | Free | 5 video exports/month |
| Pro | $19/month | Unlimited exports + TikTok auto-posting + scheduling |
| Agency | $79/month | Pro + 5 team seats + API + priority support |

### Revenue at scale (examples)
- 100 Pro users → $1,900/month
- 10 Agency users → $790/month
- 500 Pro users → $9,500/month

---

## Launch Checklist

### 1. Set up environment variables
Copy `.env.example` to `.env` and fill in:
```
SECRET_KEY=<generate with: python3 -c "import secrets; print(secrets.token_hex(32))">
```

### 2. Set up Stripe (to accept payments)
1. Create a free account at [stripe.com](https://stripe.com)
2. Go to **Products** → Create two products:
   - **TikViral Pro** — $19/month recurring
   - **TikViral Agency** — $79/month recurring
3. Copy the **Price IDs** (start with `price_`) into `.env`:
   ```
   STRIPE_PRO_PRICE_ID=price_xxx
   STRIPE_AGENCY_PRICE_ID=price_xxx
   ```
4. Go to **Developers → API Keys** and copy your secret key:
   ```
   STRIPE_SECRET_KEY=sk_live_xxx
   ```
5. Set up a webhook at **Developers → Webhooks**:
   - Endpoint URL: `https://yourdomain.com/billing/webhook`
   - Events: `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`
   - Copy the webhook secret: `STRIPE_WEBHOOK_SECRET=whsec_xxx`

### 3. Deploy (cheapest options)
**Railway.app** (recommended — $5/month, 1-click deploy):
```
railway login
railway up
```

**Render.com** (free tier available):
- Connect GitHub repo
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2`

**Heroku**:
```
heroku create tikviral-pro
git push heroku main
heroku config:set SECRET_KEY=xxx STRIPE_SECRET_KEY=xxx ...
```

### 4. Connect TikTok API (for auto-posting feature)
1. Go to [developers.tiktok.com](https://developers.tiktok.com)
2. Create an app
3. Request `video.publish` scope
4. Add your deployed URL as redirect URI
5. Fill in `TIKTOK_CLIENT_KEY` and `TIKTOK_CLIENT_SECRET` in `.env`

### 5. Get your first customers
- Post on TikTok about the tool (dogfood it!)
- Share in creator Facebook groups
- Post on Reddit: r/TikTok, r/socialmedia, r/juststart
- List on Product Hunt
- Cold DM TikTok creators with <10K followers (most motivated to grow)

---

## Technical Architecture

```
/ (landing page — converts visitors)
/signup, /login, /logout (auth)
/app (main editor — requires login)
/pricing (pricing page)
/billing/checkout/<plan> → Stripe Checkout
/billing/success → confirmation page
/billing/portal → Stripe Customer Portal (manage/cancel)
/billing/webhook → Stripe webhook (update plan on payment)
/api/* (all gated by login; post routes gated by Pro plan)
```

### Usage enforcement
- Free: 5 exports/month tracked in `usage_log` SQLite table
- Pro/Agency: unlimited (bypass check entirely)
- Posting to TikTok: Pro/Agency only (hard gate, returns 403 with upgrade prompt)

### Database
SQLite (`tikviral.db`) — upgrade to PostgreSQL for production scale.
Two tables: `users` and `usage_log`.
