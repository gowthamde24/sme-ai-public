This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Tests: staying green without a rerun

CI runs the web tests in two parallel parts (`web-tests (1)` and `(2)`), then `node scripts/check-slow-tests.mjs`. A red that goes green on rerun is a bug in the test: fix the test.

* **One wait limit.** `findBy*` and `waitFor` wait 8 s (`vitest.setup.ts`), a test 20 s (`vitest.config.mts`). Do not set `asyncUtilTimeout` in a test file (`test/ci-stability.test.ts` fails on it) and do not pass a short `{ timeout }` to a wait.
* **Wait for the result, never read it in the same tick.** After a click or a resolved mock, a state update lands a tick later: use `await screen.findBy...` or `await waitFor(...)`, also for "it is gone now" (`queryBy...` is `null`). A bare `getBy...` or `expect(queryBy...)` straight after an `await` is the usual random red.
* **Time: fake timers, not waiting.** If the code waits (a poll, a retry, "2 minutes later"), use `vi.useFakeTimers` and `advanceTimersByTimeAsync`; a test must never wait for real seconds. Restore real timers in `finally`.
* **Many `expect()` in a loop are slow.** Collect the offenders in a plain loop and assert once (`expect(found).toEqual([])`): tens of thousands of matchers took 8 s on a CI runner.
* **Slow-test guard.** No test may take over 3 s (the guard fails CI; the baseline in `scripts/slow-tests-baseline.json` only shrinks). Before a push: `npx vitest run --reporter=default --reporter=json --outputFile=vitest-report.json` then `node scripts/check-slow-tests.mjs vitest-report.json`.
* **Check a flaky test under load**, not on a quiet machine: run it several times with the CPU busy (for example `yes > /dev/null` in eight background shells) and keep it only when every run passes.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
