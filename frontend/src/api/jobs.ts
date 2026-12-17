import { apiClient } from './client'

/**
 * Background jobs: heavy work (simulations, optimizer solves) runs on the worker.
 * POST /jobs/{kind} returns at once; we wait for the job, then read the stored result.
 */

export type JobStatus = 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED'

export interface Job {
  job_id: string
  kind: 'simulation' | 'optimization'
  status: JobStatus
  result_id: string | null
  error: string | null
  mode: 'worker' | 'inline'
}

/** Poll delay: quick at first (most jobs take well under a second), then back off to 2 s. */
export function pollDelayMs(attempt: number): number {
  return Math.min(2000, 250 * 2 ** Math.min(attempt, 3))
}

export class JobFailedError extends Error {
  constructor(public job: Job) {
    super(job.error || 'The job failed.')
  }
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

export async function waitForJob(jobId: string, timeoutMs = 180_000): Promise<Job> {
  const started = Date.now()
  for (let attempt = 0; ; attempt++) {
    const job = await apiClient.get<Job>(`/jobs/${jobId}`)
    if (job.status === 'SUCCEEDED') return job
    if (job.status === 'FAILED') throw new JobFailedError(job)
    if (Date.now() - started > timeoutMs) throw new Error('The job is taking longer than expected. Check again later.')
    await sleep(pollDelayMs(attempt))
  }
}

/** Queue a job and resolve with its result id once it succeeds. */
export async function runJob(kind: Job['kind'], body: unknown): Promise<string> {
  const job = await apiClient.post<Job>(`/jobs/${kind}`, body)
  const done = job.status === 'SUCCEEDED' ? job : await waitForJob(job.job_id)
  return done.result_id as string
}
