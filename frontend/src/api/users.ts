import { apiClient } from './client'

export type Role = 'ADMIN' | 'DOCTOR' | 'OPERATIONS_MANAGER'

export interface UserRecord {
  user_id: string
  email: string
  name: string
  role: Role
  department_id: string | null
  is_active: boolean
  last_login_at: string | null
  permissions: string[]
  created_at?: string
}

export interface NewUser {
  email: string
  name: string
  password: string
  role: Role
  department_id?: string | null
}

export const usersApi = {
  list: () => apiClient.get<UserRecord[]>('/users'),
  create: (body: NewUser) => apiClient.post<UserRecord>('/users', body),
  update: (id: string, body: Partial<Pick<UserRecord, 'role' | 'department_id' | 'is_active'>>) =>
    apiClient.patch<UserRecord>(`/users/${encodeURIComponent(id)}`, body),
}

export const ROLE_LABELS: Record<Role, string> = {
  ADMIN: 'Administrator',
  OPERATIONS_MANAGER: 'Operations manager',
  DOCTOR: 'Doctor',
}
