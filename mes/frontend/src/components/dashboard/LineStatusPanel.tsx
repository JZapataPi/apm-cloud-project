import type { LineStatus, MachineState } from '../../api/types';
import { fmtAge, fmtDateTimeSec, fmtInt } from '../../lib/format';
import { Icon } from '../Icon';
import { StatusBadge } from '../ui/StatusBadge';

type StationState = 'on' | 'off' | 'stopped' | 'nodata';

function machine(state: MachineState): { state: StationState; label: string } {
  if (state === 'ON') return { state: 'on', label: 'En marcha' };
  if (state === 'OFF') return { state: 'off', label: 'Apagada' };
  return { state: 'nodata', label: 'Sin datos' };
}

// nEstado: 0 Reposo, 1 Operando, 2 Parado. Only "Parado" is flagged in amber.
function robot(code: number | null, label: string): { state: StationState; label: string } {
  if (code === 1) return { state: 'on', label };
  if (code === 0) return { state: 'off', label };
  if (code === 2) return { state: 'stopped', label };
  return { state: 'nodata', label };
}

interface StationProps {
  equip: string;
  name: string;
  state: StationState;
  stateLabel: string;
  counters: { label: string; value: number | null | undefined }[];
}

function Station({ equip, name, state, stateLabel, counters }: StationProps) {
  return (
    <div className="station" data-state={state}>
      <span className="station__equip">{equip}</span>
      <span className="station__name">{name}</span>
      <span className="station__state">
        <span className="station__lamp" aria-hidden="true" />
        {stateLabel}
      </span>
      <dl className="station__counters">
        {counters.map((c) => (
          <div key={c.label} style={{ display: 'contents' }}>
            <dt>{c.label}</dt>
            <dd>{fmtInt(c.value ?? null)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/**
 * Line mimic built from the latest tag_history values: bags machine, cups filler, robot
 * cell and finished boxes. The conveyor under a running station moves briefly after each
 * reading (`readingKey` changes on every refresh, which restarts the short animation).
 */
export function LineStatusPanel({ status, readingKey }: { status: LineStatus; readingKey: string }) {
  const bags = machine(status.bags_machine);
  const cups = machine(status.cups_machine);
  const rob = robot(status.robot_state, status.robot_state_label);
  const c = status.counters;

  return (
    <section className="panel" aria-labelledby="line-status-title">
      <div className="panel__header">
        <div>
          <h2 id="line-status-title">Estado de línea</h2>
          <p>
            Última lectura del SCADA: {fmtDateTimeSec(status.last_update)} ({fmtAge(status.last_update)})
          </p>
        </div>
        {status.stale ? (
          <StatusBadge tone="warning" label="Sin datos recientes" title="Ningún tag se actualizó en los últimos 60 s" />
        ) : (
          <StatusBadge tone="active" label="Datos en vivo" />
        )}
      </div>
      {status.stale ? (
        <div className="notice notice--warning" style={{ margin: '14px 20px 0' }}>
          <Icon name="alert" />
          <span>
            El SCADA no ha enviado lecturas en el último minuto. Los estados mostrados pueden no reflejar la línea
            ahora mismo; revise la comunicación en Node-RED.
          </span>
        </div>
      ) : null}
      <div className="line-flow">
        <Station
          equip="EMP-401"
          name="Máquina de bolsas"
          state={bags.state}
          stateLabel={bags.label}
          counters={[
            { label: 'Bolsas', value: c.count_bolsas },
            { label: 'Final de banda', value: c.count_bolsas_final_banda },
          ]}
        />
        <Station
          equip="LL-402"
          name="Envasadora de vasos"
          state={cups.state}
          stateLabel={cups.label}
          counters={[
            { label: 'Vasos', value: c.count_vasos },
            { label: 'Final de banda', value: c.count_vasos_final_banda },
          ]}
        />
        <Station
          equip="Robot ABB"
          name="Celda robótica"
          state={rob.state}
          stateLabel={rob.label}
          counters={[{ label: 'Ciclos', value: c.nCiclos }]}
        />
        <Station
          equip="Salida"
          name="Cajas finales"
          state={c.contador_cajas_finales == null ? 'nodata' : 'on'}
          stateLabel={c.contador_cajas_finales == null ? 'Sin datos' : 'Contando'}
          counters={[{ label: 'Cajas', value: c.contador_cajas_finales }]}
        />
      </div>
      <div className="conveyor-track" aria-hidden="true" key={readingKey}>
        <div className="conveyor">
          <div className="conveyor__segment" data-running={bags.state === 'on' && !status.stale} />
        </div>
        <div className="conveyor">
          <div className="conveyor__segment" data-running={cups.state === 'on' && !status.stale} />
        </div>
        <div className="conveyor">
          <div className="conveyor__segment" data-running={rob.state === 'on' && !status.stale} />
        </div>
        <div className="conveyor">
          <div className="conveyor__segment" />
        </div>
      </div>
    </section>
  );
}
