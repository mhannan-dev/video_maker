## 1. Planning
- [x] 1.1 Specify the DELETE contract, stopped-job rule, ownership protection, and permanent file cleanup.

## 2. FastAPI
- [x] 2.1 Add locked workspace-scoped deletion in `JobStore`; stage files, transactionally delete the job and dependent rows, restore files if the database operation fails, and retain shared uploads or shared outputs.
- [x] 2.2 Add `DELETE /api/jobs/{job_id}` with authentication, CSRF, 204/404/409 behavior; inspect the route and ownership/status branches.

## 3. Web
- [x] 3.1 Add the Jobs-page Remove action and accessible confirmation dialog, protect active jobs, and update the list on success; inspect the rendered component paths and API call.
