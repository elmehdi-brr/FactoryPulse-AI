
import { apiRequest } from './api'
import type {
  MachineMaintenanceRecord,
} from '../types/machine'

export type CreateMaintenanceRecordPayload = Pick<
  MachineMaintenanceRecord,
  'machine_id' | 'maintenance_type' | 'description'
> &
  Partial<
    Pick<
      MachineMaintenanceRecord,
      | 'alert_id'
      | 'performed_by_user_id'
      | 'status'
      | 'performed_at'
    >
  >

export async function getMaintenanceRecords(): Promise<
  MachineMaintenanceRecord[]
> {
  return apiRequest<MachineMaintenanceRecord[]>(
    '/maintenance-records',
  )
}

export async function getMaintenanceRecordById(
  recordId: number,
): Promise<MachineMaintenanceRecord> {
  return apiRequest<MachineMaintenanceRecord>(
    `/maintenance-records/${recordId}`,
  )
}

export async function createMaintenanceRecord(
  payload: CreateMaintenanceRecordPayload,
): Promise<MachineMaintenanceRecord> {
  return apiRequest<MachineMaintenanceRecord>(
    '/maintenance-records',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    },
  )
}

export async function updateMaintenanceRecord(
  recordId: number,
  payload: Pick<MachineMaintenanceRecord, 'status'>,
): Promise<MachineMaintenanceRecord> {
  return apiRequest<MachineMaintenanceRecord>(
    `/maintenance-records/${recordId}`,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
    },
  )
}
