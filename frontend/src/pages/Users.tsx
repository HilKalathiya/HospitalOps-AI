import { FormEvent, useState } from 'react'
import { ShieldCheck, UserPlus } from 'lucide-react'
import { ROLE_LABELS, usersApi, type Role, type UserRecord } from '../api/users'
import { useAuth } from '../context/AuthContext'
import { useAsync } from '../lib/useAsync'
import { fmt } from '../lib/format'
import { Badge, Button, Card, CardHeader, ErrorState, Field, PageHeader, Skeleton } from '../ui/primitives'

const ROLES: Role[] = ['ADMIN', 'OPERATIONS_MANAGER', 'DOCTOR']

function NewUserForm({ onCreated }: { onCreated: () => void }) {
  const [form, setForm] = useState({ name: '', email: '', password: '', role: 'DOCTOR' as Role, department_id: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      await usersApi.create({ ...form, department_id: form.department_id.trim() || null })
      setForm({ name: '', email: '', password: '', role: 'DOCTOR', department_id: '' })
      onCreated()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader icon={<UserPlus className="h-4 w-4" />} title="Add a user" />
      <form onSubmit={submit} className="space-y-3 p-5">
        <Field label="Full name"><input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Email"><input className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
        <Field label="Temporary password" hint="At least 8 characters"><input className="input" type="password" minLength={8} required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Role">
            <select className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
              {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
            </select>
          </Field>
          <Field label="Department"><input className="input" placeholder="e.g. ICU" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} /></Field>
        </div>
        {error && <p className="text-[12.5px] text-risk-critical">{error}</p>}
        <Button type="submit" variant="primary" className="w-full" loading={busy}>Create user</Button>
      </form>
    </Card>
  )
}

function UserRow({ u, self, canManage, onChanged }: { u: UserRecord; self: boolean; canManage: boolean; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string>()
  async function patch(body: Parameters<typeof usersApi.update>[1]) {
    setBusy(true)
    setError(undefined)
    try {
      await usersApi.update(u.user_id, body)
      onChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }
  const locked = !canManage || self || busy
  return (
    <tr className="border-t border-line/60 align-top">
      <td className="px-2 py-3">
        <div className="font-medium text-fg">{u.name} {self && <Badge tone="brand" className="ml-1">You</Badge>}</div>
        <div className="text-[12px] text-fg-3">{u.email}</div>
        {error && <div className="mt-1 text-[12px] text-risk-critical">{error}</div>}
      </td>
      <td className="px-2 py-3">
        <select className="input h-8 min-w-[180px] py-0 text-[12.5px]" disabled={locked} value={u.role} onChange={(e) => patch({ role: e.target.value as Role })}>
          {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
        </select>
      </td>
      <td className="px-2 py-3 text-fg-2">{u.department_id ?? '—'}</td>
      <td className="num px-2 py-3 text-fg-2">{u.permissions.length}</td>
      <td className="px-2 py-3 text-fg-3">{u.last_login_at ? fmt.ago(u.last_login_at) : 'Never'}</td>
      <td className="px-2 py-3 text-right">
        {u.is_active ? (
          <Button size="sm" variant="ghost" disabled={locked} onClick={() => patch({ is_active: false })}>Deactivate</Button>
        ) : (
          <Button size="sm" variant="success" disabled={locked} onClick={() => patch({ is_active: true })}>Reactivate</Button>
        )}
      </td>
    </tr>
  )
}

export default function Users() {
  const { user, hasPermission } = useAuth()
  const users = useAsync(() => usersApi.list(), [])
  const canManage = hasPermission('users.manage')

  return (
    <>
      <PageHeader
        title="Users & roles"
        description="Who can sign in and what each role may do. Permissions come from the role; they are enforced by the API, not just hidden in the UI."
        actions={users.data && <Badge>{users.data.filter((u) => u.is_active).length} active of {users.data.length}</Badge>}
      />
      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <Card>
          <CardHeader icon={<ShieldCheck className="h-4 w-4" />} title="Accounts" />
          <div className="overflow-x-auto p-3">
            {users.error ? (
              <ErrorState error={users.error} onRetry={users.reload} />
            ) : !users.data ? (
              <Skeleton className="h-48" />
            ) : (
              <table className="w-full text-[13px]">
                <thead>
                  <tr className="text-left">
                    <th className="label px-2 pb-2">User</th>
                    <th className="label px-2 pb-2">Role</th>
                    <th className="label px-2 pb-2">Department</th>
                    <th className="label px-2 pb-2">Permissions</th>
                    <th className="label px-2 pb-2">Last sign-in</th>
                    <th className="label px-2 pb-2" />
                  </tr>
                </thead>
                <tbody>
                  {users.data.map((u) => (
                    <UserRow key={u.user_id} u={u} self={u.user_id === user?.user_id} canManage={canManage} onChanged={users.reload} />
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
        {canManage && <NewUserForm onCreated={users.reload} />}
      </div>
    </>
  )
}
