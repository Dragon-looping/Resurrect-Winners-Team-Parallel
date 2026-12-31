# Deployment checklist

Target: Neon Free (PostgreSQL), Render Free (API), Vercel Hobby (web). Cost: $0 per month.
Provider limits below were read from their documentation on 31 December 2026.

## 1. Before pushing

- [ ] `pytest` passes in `services/api`; `npm run typecheck` and `npm run build` pass in `apps/web`.
- [ ] `git status` shows no `.env`, database or log files staged.
- [ ] The branch with `render.yaml` is on GitHub.
- [ ] If the repository is private: Vercel Hobby cannot deploy it from a GitHub organisation, and the commit author must be the owner of the Vercel account.

## 2. Database (Neon)

- [ ] Create a free project in **AWS Singapore**, the same region as the API in `render.yaml`. The region cannot be changed later.
- [ ] Copy the **direct** connection string: turn connection pooling off, so the host has no `-pooler`. Keep `?sslmode=require`.
- [ ] Store it in a password manager. Do not commit it or paste it into chat.

## 3. API (Render)

- [ ] **New > Blueprint**, select the repository and branch.
- [ ] Confirm that the preview lists one **Free** web service and **no database**. Stop if it shows a price.
- [ ] Enter `DATABASE_URL` (from step 2) and `CORS_ORIGINS` (`https://<project>.vercel.app`, no trailing slash; correct it in step 5 if the name differs).
- [ ] `SEED_DEMO_DATA` is `true` by default and fills an empty database with sample orders. Change it to `false` in `render.yaml` before the first deploy if you want to start with real data.
- [ ] Apply. The log should show the migrations and then `Application startup complete`.
- [ ] `https://<service>.onrender.com/health/ready` returns `"status":"ready"`.
- [ ] `https://<service>.onrender.com/orders` returns 401 without a key.

## 4. Web (Vercel)

- [ ] **Add New > Project**, import the repository, set **Root Directory** to `apps/web`.
- [ ] Add `VITE_API_BASE_URL` = `https://<service>.onrender.com` for Production and Preview. It is public, so never put a secret in a `VITE_` variable.
- [ ] Deploy.

## 5. Connect and verify

- [ ] If the Vercel URL differs from `CORS_ORIGINS`, correct it in Render and redeploy the API.
- [ ] In Render **Environment**, copy `OPERATOR_ACCESS_KEY`. Share it only with people who may see and change live data.
- [ ] Open `/procurement`, enter the key, open the **Shortages** tab: Motors and Copper wire appear.
- [ ] Open `/planner`, choose **LIVE API**: three `DEMO-` orders appear. Approve one, refresh, and it is still approved.
- [ ] Open `/customer/request`, choose **LIVE API**, submit an order, and see it in the planner.
- [ ] Refresh a deep link such as `/planner`: no 404.
- [ ] **Persistence:** use **Manual Deploy > Restart service** in Render; the order is still there.
- [ ] Mobile (optional): set `EXPO_PUBLIC_API_BASE_URL`, sign in as `wh-mangaluru` with `SETUVYUHA_SEED_WAREHOUSE_PASSWORD` from Render.

## Running on the free plans

| Limit | Effect |
| :--- | :--- |
| Render sleeps after 15 minutes without traffic | The first request then takes about a minute. Open the site before a demo. |
| Render allows 750 free hours a month | Enough for one service running all month |
| Render blocks SMTP ports 25, 465 and 587 | Supplier email needs a provider that accepts another port, such as 2525 |
| Neon suspends after 5 idle minutes and wakes on use | Data is kept |
| Neon allows 1 GB and 100 compute hours a month | Past the hours, the database stops until the next billing period |
| Neon keeps 6 hours of history | Take your own backups with `pg_dump` |

**First upgrade:** a paid Render instance (from $7 a month) removes the sleep and the SMTP block. Change `plan: free` to `plan: 0.5c-512mb` in `render.yaml`.

## Rollback

- **Web:** promote the previous deployment in Vercel.
- **API:** roll back to the previous deploy in Render. Migrations are not reversed, so take a `pg_dump` before any deploy that adds one.
- **Leaked operator key:** replace `OPERATOR_ACCESS_KEY` in Render and redeploy; the old key stops working.
