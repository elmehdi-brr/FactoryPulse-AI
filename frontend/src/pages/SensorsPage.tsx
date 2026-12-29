
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Pencil,
  Plus,
  Power,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react'
import { motion } from 'motion/react'
import {
  useEffect,
  useMemo,
  useState,
} from 'react'
import type { FormEvent } from 'react'

import { useAuth } from '../auth/authContext'
import { ApiError } from '../services/api'
import { getMachines } from '../services/machines'
import {
  createSensor,
  getSensors,
  updateSensor,
} from '../services/sensors'
import type {
  Machine,
  MachineSensor,
} from '../types/machine'

type SensorFormMode = 'create' | 'edit' | null

type SensorDraft = {
  machine_id: string
  name: string
  sensor_type: string
  unit: string
}

const EMPTY_DRAFT: SensorDraft = {
  machine_id: '',
  name: '',
  sensor_type: '',
  unit: '',
}

const MANAGEMENT_ROLES = [
  'admin',
  'manager',
  'technician',
]

function normalizeValue(value: string): string {
  return value.trim().toLowerCase()
}

function formatLabel(value: string): string {
  return value
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (character) =>
      character.toUpperCase(),
    )
}

function getErrorMessage(
  error: unknown,
  fallback: string,
): string {
  return error instanceof ApiError
    ? error.message
    : fallback
}

function isActive(sensor: MachineSensor): boolean {
  return normalizeValue(sensor.status) === 'active'
}

function formatDate(value: string): string {
  const date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return 'Unknown date'
  }

  return date.toLocaleString([], {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

function getStatusClass(status: string): string {
  return normalizeValue(status) === 'active'
    ? 'settings-sensor-status settings-sensor-status-active'
    : 'settings-sensor-status sensor-management-status-inactive'
}

export function SensorsPage() {
  const { user } = useAuth()

  const role = normalizeValue(user?.role_name ?? '')

  const canManage = MANAGEMENT_ROLES.includes(role)

  const [sensors, setSensors] =
    useState<MachineSensor[]>([])

  const [machines, setMachines] =
    useState<Machine[]>([])

  const [selectedSensorId, setSelectedSensorId] =
    useState<number | null>(null)

  const [loading, setLoading] = useState(true)

  const [pageError, setPageError] =
    useState<string | null>(null)

  const [actionError, setActionError] =
    useState<string | null>(null)

  const [feedback, setFeedback] =
    useState<string | null>(null)

  const [search, setSearch] = useState('')

  const [statusFilter, setStatusFilter] =
    useState('all')

  const [machineFilter, setMachineFilter] =
    useState('all')

  const [formMode, setFormMode] =
    useState<SensorFormMode>(null)

  const [editingSensorId, setEditingSensorId] =
    useState<number | null>(null)

  const [draft, setDraft] =
    useState<SensorDraft>(EMPTY_DRAFT)

  const [saving, setSaving] = useState(false)

  const [updatingStatus, setUpdatingStatus] =
    useState(false)

  const [formError, setFormError] =
    useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    async function loadWorkspace() {
      setLoading(true)
      setPageError(null)

      try {
        const [sensorResults, machineResults] =
          await Promise.all([
            getSensors(),
            getMachines(),
          ])

        if (cancelled) return

        setSensors(sensorResults)
        setMachines(machineResults)
      } catch (error) {
        if (!cancelled) {
          setPageError(
            getErrorMessage(
              error,
              'Unable to load sensors and machines.',
            ),
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadWorkspace()

    return () => {
      cancelled = true
    }
  }, [])

  const machinesById = useMemo(
    () =>
      new Map(
        machines.map((machine) => [
          machine.id,
          machine,
        ]),
      ),
    [machines],
  )

  const selectedSensor =
    sensors.find(
      (sensor) => sensor.id === selectedSensorId,
    ) ?? null

  const selectedMachine = selectedSensor
    ? machinesById.get(selectedSensor.machine_id)
    : undefined

  const activeCount = sensors.filter(
    isActive,
  ).length

  const inactiveCount = sensors.filter(
    (sensor) =>
      normalizeValue(sensor.status) === 'inactive',
  ).length



  const filteredSensors = useMemo(() => {
    const query = normalizeValue(search)

    return sensors.filter((sensor) => {
      const machine =
        machinesById.get(sensor.machine_id)

      const searchFields = [
        String(sensor.id),
        sensor.name,
        sensor.sensor_type,
        sensor.unit,
        sensor.status,
        machine?.name ?? '',
        machine?.code ?? '',
      ]

      const matchesSearch =
        !query ||
        searchFields.some((value) =>
          normalizeValue(value).includes(query),
        )

      const matchesStatus =
        statusFilter === 'all' ||
        normalizeValue(sensor.status) === statusFilter

      const matchesMachine =
        machineFilter === 'all' ||
        sensor.machine_id === Number(machineFilter)

      return (
        matchesSearch &&
        matchesStatus &&
        matchesMachine
      )
    })
  }, [
    sensors,
    machinesById,
    search,
    statusFilter,
    machineFilter,
  ])

  function clearMessages() {
    setActionError(null)
    setFormError(null)
    setFeedback(null)
  }

  function closeForm() {
    if (saving) return

    setFormMode(null)
    setEditingSensorId(null)
    setDraft(EMPTY_DRAFT)
    setFormError(null)
  }

  function openCreateForm() {
    if (!canManage) return

    setSelectedSensorId(null)
    setEditingSensorId(null)
    setDraft(EMPTY_DRAFT)
    setFormError(null)
    setFormMode('create')
    clearMessages()
  }

  function openEditForm(sensor: MachineSensor) {
    if (!canManage) return

    setEditingSensorId(sensor.id)

    setDraft({
      machine_id: String(sensor.machine_id),
      name: sensor.name,
      sensor_type: sensor.sensor_type,
      unit: sensor.unit,
    })

    setFormError(null)
    setFormMode('edit')
    clearMessages()
  }

  function selectSensor(sensor: MachineSensor) {
    setSelectedSensorId((current) =>
      current === sensor.id ? null : sensor.id,
    )

    setFormMode(null)
    setEditingSensorId(null)
    clearMessages()
  }

  async function handleSave(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault()

    if (!canManage || saving || !formMode) {
      return
    }

    clearMessages()

    const machineId = Number(draft.machine_id)
    const name = draft.name.trim()
    const sensorType = draft.sensor_type.trim()
    const unit = draft.unit.trim()

    if (
      !Number.isInteger(machineId) ||
      !machinesById.has(machineId)
    ) {
      setFormError('Please select a valid machine.')
      return
    }

    if (!name || !sensorType || !unit) {
      setFormError(
        'Please complete all required fields.',
      )
      return
    }

    setSaving(true)

    try {
      const payload = {
        machine_id: machineId,
        name,
        sensor_type: sensorType,
        unit,
      }

      if (formMode === 'create') {
        const created = await createSensor({
          ...payload,
          status: 'active',
        })

        setSensors((current) => [
          created,
          ...current,
        ])

        setSelectedSensorId(created.id)

        setFeedback(
          `${created.name} was registered successfully.`,
        )
      } else {
        if (editingSensorId === null) {
          throw new Error('No sensor selected for editing.')
        }

        const updated = await updateSensor(
          editingSensorId,
          payload,
        )

        setSensors((current) =>
          current.map((sensor) =>
            sensor.id === updated.id
              ? updated
              : sensor,
          ),
        )

        setSelectedSensorId(updated.id)

        setFeedback(
          `${updated.name} was updated successfully.`,
        )
      }

      setFormMode(null)
      setEditingSensorId(null)
      setDraft(EMPTY_DRAFT)
      setFormError(null)
    } catch (error) {
      setFormError(
        getErrorMessage(
          error,
          'Unable to save the sensor.',
        ),
      )
    } finally {
      setSaving(false)
    }
  }

  async function handleStatusChange() {
    if (
      !selectedSensor ||
      !canManage ||
      updatingStatus ||
      saving
    ) {
      return
    }

    const nextStatus = isActive(selectedSensor)
      ? 'inactive'
      : 'active'

    setUpdatingStatus(true)
    setActionError(null)
    setFeedback(null)

    try {
      const updated = await updateSensor(
        selectedSensor.id,
        { status: nextStatus },
      )

      setSensors((current) =>
        current.map((sensor) =>
          sensor.id === updated.id
            ? updated
            : sensor,
        ),
      )

      setFeedback(
        `${updated.name} is now ${formatLabel(updated.status)}.`,
      )
    } catch (error) {
      setActionError(
        getErrorMessage(
          error,
          'Unable to update sensor status.',
        ),
      )
    } finally {
      setUpdatingStatus(false)
    }
  }

  return (
    <div className="settings-page sensor-management-page">
      <section className="page-heading settings-heading">
        <div>
          <p className="page-eyebrow">
            Telemetry administration
          </p>

          <h1>Sensors.</h1>

          <p>
            Register and manage factory sensors,
            machine associations, and operational status.
          </p>
        </div>

        <div className="sensor-management-heading-actions">
          <div className="settings-access-pill">
            <ShieldCheck size={16} />
            {canManage
              ? 'Management access'
              : 'Read-only access'}
          </div>

          {canManage && (
            <button
              type="button"
              className="sensor-management-add-button"
              disabled={loading || machines.length === 0}
              onClick={openCreateForm}
            >
              <Plus size={16} />
              Add sensor
            </button>
          )}
        </div>
      </section>

      {pageError && (
        <div
          className="dashboard-data-error"
          role="alert"
        >
          <AlertTriangle size={17} />

          <div>
            <strong>Sensor inventory unavailable</strong>
            <span>{pageError}</span>
          </div>
        </div>
      )}

      <section className="settings-summary-grid">
        <motion.article
          className="settings-summary-card"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <div className="settings-summary-icon">
            <Cpu size={19} />
          </div>

          <span>Registered sensors</span>

          <strong>
            {loading ? '—' : sensors.length}
          </strong>

          <small>
            Total telemetry devices in the inventory
          </small>
        </motion.article>

        <motion.article
          className="settings-summary-card"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.05 }}
        >
          <div className="settings-summary-icon">
            <Activity size={19} />
          </div>

          <span>Active sensors</span>

          <strong>
            {loading ? '—' : activeCount}
          </strong>

          <small>
            Sensors accepting new readings
          </small>
        </motion.article>

        <motion.article
          className="settings-summary-card"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
        >
          <div className="settings-summary-icon">
            <Power size={19} />
          </div>

          <span>Inactive sensors</span>

          <strong>
            {loading ? '—' : inactiveCount}
          </strong>

          <small>
            History preserved, ingestion disabled
          </small>
        </motion.article>
      </section>

      <section className="settings-workspace sensor-management-workspace">
        <aside className="settings-sensor-panel">
          <div className="settings-panel-heading">
            <div>
              <span className="panel-eyebrow">
                Inventory
              </span>

              <h2>Sensor register</h2>
            </div>

            <span className="settings-count">
              {filteredSensors.length}
            </span>
          </div>

          <label className="sensor-management-search">
            <Search size={16} />

            <input
              type="search"
              value={search}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Search sensors or machines..."
              aria-label="Search sensors"
            />
          </label>

          <div className="sensor-management-filters">
            <label className="settings-field">
              <span>Status</span>

              <select
                className="settings-input"
                value={statusFilter}
                onChange={(event) =>
                  setStatusFilter(event.target.value)
                }
              >
                <option value="all">All statuses</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </label>

            <label className="settings-field">
              <span>Machine</span>

              <select
                className="settings-input"
                value={machineFilter}
                onChange={(event) =>
                  setMachineFilter(event.target.value)
                }
              >
                <option value="all">All machines</option>

                {machines.map((machine) => (
                  <option
                    key={machine.id}
                    value={machine.id}
                  >
                    {machine.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {loading ? (
            <div className="settings-state">
              Loading sensors...
            </div>
          ) : filteredSensors.length === 0 ? (
            <div className="settings-empty">
              <Cpu size={24} />

              <strong>
                {sensors.length === 0
                  ? 'No sensors registered'
                  : 'No matching sensors'}
              </strong>

              <span>
                {sensors.length === 0
                  ? 'Register a sensor to a machine to begin collecting telemetry.'
                  : 'Change the search or filters to see other sensors.'}
              </span>
            </div>
          ) : (
            <div className="settings-sensor-list">
              {filteredSensors.map((sensor) => {
                const machine =
                  machinesById.get(sensor.machine_id)

                const active =
                  sensor.id === selectedSensorId

                return (
                  <button
                    key={sensor.id}
                    type="button"
                    className={
                      active
                        ? 'settings-sensor-option settings-sensor-option-selected'
                        : 'settings-sensor-option'
                    }
                    onClick={() => selectSensor(sensor)}
                    aria-pressed={active}
                  >
                    <span className="settings-sensor-icon">
                      <Cpu size={17} />
                    </span>

                    <span className="settings-sensor-copy">
                      <strong>{sensor.name}</strong>

                      <small>
                        {machine?.name ??
                          `Machine #${sensor.machine_id}`}
                      </small>

                      <small>
                        {formatLabel(sensor.sensor_type)}
                        {' · '}
                        {sensor.unit}
                      </small>
                    </span>

                    <span className={getStatusClass(sensor.status)}>
                      {formatLabel(sensor.status)}
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </aside>

        <div className="settings-config-panel">
          {formMode ? (
            <>
              <header className="settings-config-heading">
                <div>
                  <span className="panel-eyebrow">
                    Sensor administration
                  </span>

                  <h2>
                    {formMode === 'create'
                      ? 'Register sensor'
                      : 'Edit sensor'}
                  </h2>

                  <p>
                    {formMode === 'create'
                      ? 'Add a telemetry device to an existing machine.'
                      : 'Update the selected sensor information and machine association.'}
                  </p>
                </div>

                <button
                  type="button"
                  className="sensor-management-close-button"
                  disabled={saving}
                  onClick={closeForm}
                  aria-label="Close sensor form"
                >
                  <X size={17} />
                </button>
              </header>

              <div className="settings-config-intro">
                All fields are required. New sensors start
                with Active status.
              </div>

              <form
                className="settings-config-form"
                onSubmit={(event) => void handleSave(event)}
              >
                <div className="settings-section-heading">
                  <Cpu size={17} />
                  <h3>Sensor information</h3>
                </div>

                <div className="settings-field-grid">
                  <label className="settings-field">
                    <span>Machine association</span>

                    <small>
                      Choose the machine this sensor belongs to.
                    </small>

                    <select
                      className="settings-input"
                      value={draft.machine_id}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          machine_id: event.target.value,
                        }))
                      }
                      required
                    >
                      <option value="">
                        Select a machine
                      </option>

                      {machines.map((machine) => (
                        <option
                          key={machine.id}
                          value={machine.id}
                        >
                          {machine.name} ({machine.code})
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="settings-field">
                    <span>Sensor name</span>

                    <small>
                      A clear name for identifying the device.
                    </small>

                    <input
                      className="settings-input"
                      type="text"
                      maxLength={120}
                      value={draft.name}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          name: event.target.value,
                        }))
                      }
                      placeholder="e.g. Main motor temperature"
                      required
                    />
                  </label>

                  <label className="settings-field">
                    <span>Sensor type</span>

                    <small>
                      The physical measurement being monitored.
                    </small>

                    <input
                      className="settings-input"
                      type="text"
                      maxLength={50}
                      value={draft.sensor_type}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          sensor_type: event.target.value,
                        }))
                      }
                      placeholder="e.g. temperature"
                      required
                    />
                  </label>

                  <label className="settings-field">
                    <span>Measurement unit</span>

                    <small>
                      The unit returned by this sensor.
                    </small>

                    <input
                      className="settings-input"
                      type="text"
                      maxLength={30}
                      value={draft.unit}
                      onChange={(event) =>
                        setDraft((current) => ({
                          ...current,
                          unit: event.target.value,
                        }))
                      }
                      placeholder="e.g. °C, bar, rpm"
                      required
                    />
                  </label>
                </div>

                {formError && (
                  <div
                    className="settings-feedback settings-feedback-error"
                    role="alert"
                  >
                    <AlertTriangle size={17} />
                    {formError}
                  </div>
                )}

                <div className="settings-save-row">
                  <span>
                    {formMode === 'create'
                      ? 'Initial status · Active'
                      : `Editing sensor #${editingSensorId}`}
                  </span>

                  <div className="sensor-management-form-actions">
                    <button
                      type="button"
                      className="sensor-management-secondary-button"
                      disabled={saving}
                      onClick={closeForm}
                    >
                      Cancel
                    </button>

                    <button
                      type="submit"
                      className="settings-save-button"
                      disabled={saving}
                    >
                      {formMode === 'create'
                        ? <Plus size={16} />
                        : <CheckCircle2 size={16} />}

                      {saving
                        ? 'Saving...'
                        : formMode === 'create'
                          ? 'Register sensor'
                          : 'Save changes'}
                    </button>
                  </div>
                </div>
              </form>
            </>
          ) : !selectedSensor ? (
            <div className="settings-empty settings-config-empty">
              <Cpu size={26} />

              <strong>Select a sensor</strong>

              <span>
                Choose a device from the inventory to inspect
                its information and manage its operational status.
              </span>
            </div>
          ) : (
            <>
              <header className="settings-config-heading">
                <div>
                  <span className="panel-eyebrow">
                    Sensor details
                  </span>

                  <h2>{selectedSensor.name}</h2>

                  <p>
                    {selectedMachine?.name ??
                      `Machine #${selectedSensor.machine_id}`}
                    {' · '}
                    Sensor #{selectedSensor.id}
                  </p>
                </div>

                <span className={getStatusClass(selectedSensor.status)}>
                  {formatLabel(selectedSensor.status)}
                </span>
              </header>

              <p className="settings-config-intro">
                Review the registered device information,
                machine assignment, and operational state.
              </p>

              <div className="settings-config-form">
                <div className="settings-section-heading">
                  <Cpu size={17} />
                  <h3>Device information</h3>
                </div>

                <div className="sensor-management-detail-grid">
                  <div>
                    <span>Sensor ID</span>
                    <strong>#{selectedSensor.id}</strong>
                  </div>

                  <div>
                    <span>Sensor type</span>
                    <strong>
                      {formatLabel(selectedSensor.sensor_type)}
                    </strong>
                  </div>

                  <div>
                    <span>Measurement unit</span>
                    <strong>{selectedSensor.unit}</strong>
                  </div>

                  <div>
                    <span>Registered on</span>
                    <strong>
                      {formatDate(selectedSensor.created_at)}
                    </strong>
                  </div>
                </div>

                <div className="settings-section-heading">
                  <Activity size={17} />
                  <h3>Machine association</h3>
                </div>

                <div className="settings-engine-card">
                  <div className="settings-engine-icon">
                    <Cpu size={21} />
                  </div>

                  <div>
                    <strong>
                      {selectedMachine?.name ??
                        'Machine unavailable'}
                    </strong>

                    <p>
                      {selectedMachine?.code ??
                        `Machine #${selectedSensor.machine_id}`}
                      {selectedMachine?.location
                        ? ` · ${selectedMachine.location}`
                        : ''}
                    </p>
                  </div>

                  <span className="settings-engine-tag">
                    Assigned
                  </span>
                </div>

                <div className="settings-section-heading">
                  <Power size={17} />
                  <h3>Operational lifecycle</h3>
                </div>

                <div className="sensor-management-lifecycle">
                  <strong>
                    {isActive(selectedSensor)
                      ? 'Sensor is active'
                      : 'Sensor is inactive'}
                  </strong>

                  <p>
                    {isActive(selectedSensor)
                      ? 'The sensor can submit new readings. AI processing follows its separate AI configuration.'
                      : 'New readings are rejected and AI processing is skipped. Existing historical readings, predictions, and alerts are preserved.'}
                  </p>
                </div>

                {!canManage && (
                  <div className="settings-readonly-note">
                    <ShieldCheck size={17} />

                    <span>
                      Your role allows you to inspect sensor
                      information but not modify it.
                    </span>
                  </div>
                )}

                {actionError && (
                  <div
                    className="settings-feedback settings-feedback-error"
                    role="alert"
                  >
                    <AlertTriangle size={17} />
                    {actionError}
                  </div>
                )}

                {feedback && (
                  <div
                    className="settings-feedback settings-feedback-success"
                    role="status"
                  >
                    <CheckCircle2 size={17} />
                    {feedback}
                  </div>
                )}

                {canManage && (
                  <div className="settings-save-row">
                    <button
                      type="button"
                      className="sensor-management-secondary-button"
                      disabled={updatingStatus}
                      onClick={() => openEditForm(selectedSensor)}
                    >
                      <Pencil size={16} />
                      Edit sensor
                    </button>

                    <button
                      type="button"
                      className="settings-save-button"
                      disabled={updatingStatus || saving}
                      onClick={() => void handleStatusChange()}
                    >
                      <Power size={16} />

                      {updatingStatus
                        ? 'Updating...'
                        : isActive(selectedSensor)
                          ? 'Deactivate sensor'
                          : 'Activate sensor'}
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </section>
    </div>
  )
}
