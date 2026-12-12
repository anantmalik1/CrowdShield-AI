import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { Box, Compass, Maximize2, Orbit, RotateCcw } from 'lucide-react';
import ErrorBoundary from './ErrorBoundary.jsx';
import { AnimatedNumber } from './HudPrimitives.jsx';

const VENUE_W = 16;
const VENUE_D = 10;

const DEFAULT_ZONES = [
  {
    zone_id: 'Exit_Gate_1',
    name: 'Exit_Gate_1',
    status: 'NORMAL',
    person_count: 6,
    density_ppm2: 0.42,
    los_grade: 'A',
    polygonNorm: [
      [0.04, 0.2],
      [0.31, 0.26],
      [0.27, 0.86],
      [0.04, 0.86],
    ],
  },
  {
    zone_id: 'Main_Concourse',
    name: 'Main_Concourse',
    status: 'NORMAL',
    person_count: 10,
    density_ppm2: 0.78,
    los_grade: 'B',
    polygonNorm: [
      [0.31, 0.26],
      [0.68, 0.26],
      [0.73, 0.86],
      [0.27, 0.86],
    ],
  },
  {
    zone_id: 'Bottleneck_Corridor',
    name: 'Bottleneck_Corridor',
    status: 'NORMAL',
    person_count: 8,
    density_ppm2: 1.05,
    los_grade: 'C',
    polygonNorm: [
      [0.68, 0.26],
      [0.96, 0.2],
      [0.96, 0.86],
      [0.73, 0.86],
    ],
  },
];

const STATUS_PALETTE = {
  NORMAL: {
    hex: '#10b981',
    accent: '#22d3ee',
    wallOpacity: 0.22,
    floorOpacity: 0.22,
  },
  WARNING: {
    hex: '#f59e0b',
    accent: '#fbbf24',
    wallOpacity: 0.34,
    floorOpacity: 0.3,
  },
  CRITICAL: {
    hex: '#ef4444',
    accent: '#fb7185',
    wallOpacity: 0.46,
    floorOpacity: 0.4,
  },
};

function normToFloor(pt) {
  const nx = Math.min(1, Math.max(0, Number(pt?.[0] ?? 0.5)));
  const ny = Math.min(1, Math.max(0, Number(pt?.[1] ?? 0.5)));
  return [(nx - 0.5) * VENUE_W, (ny - 0.5) * VENUE_D];
}

function pointInPolygon2D(x, z, poly) {
  if (!poly || poly.length < 3) return false;
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, zi] = poly[i];
    const [xj, zj] = poly[j];
    const intersect = zi > z !== zj > z && x < ((xj - xi) * (z - zi)) / (zj - zi + 1e-9) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function polygonBounds(poly) {
  let minX = Infinity;
  let maxX = -Infinity;
  let minZ = Infinity;
  let maxZ = -Infinity;
  let sumX = 0;
  let sumZ = 0;
  for (const [x, z] of poly) {
    if (x < minX) minX = x;
    if (x > maxX) maxX = x;
    if (z < minZ) minZ = z;
    if (z > maxZ) maxZ = z;
    sumX += x;
    sumZ += z;
  }
  const n = Math.max(1, poly.length);
  return {
    minX,
    maxX,
    minZ,
    maxZ,
    cx: sumX / n,
    cz: sumZ / n,
  };
}

function samplePointInPolygon(poly, bounds, seedOffset) {
  for (let attempt = 0; attempt < 18; attempt += 1) {
    const rx = Math.sin(seedOffset * 12.9898 + attempt * 78.233) * 43758.5453;
    const rz = Math.sin(seedOffset * 93.9898 + attempt * 39.346) * 24634.6345;
    const fx = rx - Math.floor(rx);
    const fz = rz - Math.floor(rz);
    const x = bounds.minX + fx * (bounds.maxX - bounds.minX);
    const z = bounds.minZ + fz * (bounds.maxZ - bounds.minZ);
    if (pointInPolygon2D(x, z, poly)) {
      return [x, z];
    }
  }
  return [bounds.cx, bounds.cz];
}

function normalizeZones(telemetry, activeCamera) {
  const frameW = Number(activeCamera?.resolution?.[0] ?? 960) || 960;
  const frameH = Number(activeCamera?.resolution?.[1] ?? 540) || 540;
  const telZones = Array.isArray(telemetry?.zones) ? telemetry.zones : [];
  const cfgZones = Array.isArray(activeCamera?.zones) ? activeCamera.zones : [];

  let rawList = [];
  if (telZones.length > 0) {
    rawList = telZones.map((tz, i) => {
      const cfgMatch = cfgZones.find((cz) => cz.id === tz.zone_id) || cfgZones[i];
      let polyNorm = null;
      if (Array.isArray(tz.polygon_px) && tz.polygon_px.length >= 3) {
        polyNorm = tz.polygon_px.map((p) => [Number(p[0]) / frameW, Number(p[1]) / frameH]);
      } else if (Array.isArray(cfgMatch?.polygon) && cfgMatch.polygon.length >= 3) {
        polyNorm = cfgMatch.polygon;
      } else {
        polyNorm = DEFAULT_ZONES[i % DEFAULT_ZONES.length].polygonNorm;
      }
      return {
        zone_id: tz.zone_id || `zone_${i}`,
        name: tz.name || `Zone ${i + 1}`,
        status: tz.status || 'NORMAL',
        person_count: Number(tz.person_count ?? 0),
        density_ppm2: Number(tz.density_ppm2 ?? 0),
        los_grade: tz.los_grade || 'A',
        polygonNorm: polyNorm,
      };
    });
  } else if (cfgZones.length > 0) {
    rawList = cfgZones.map((cz, i) => ({
      zone_id: cz.id || `zone_${i}`,
      name: cz.name || `Zone ${i + 1}`,
      status: 'NORMAL',
      person_count: 6,
      density_ppm2: 0.5,
      los_grade: 'A',
      polygonNorm: Array.isArray(cz.polygon) && cz.polygon.length >= 3 ? cz.polygon : DEFAULT_ZONES[i % DEFAULT_ZONES.length].polygonNorm,
    }));
  } else {
    rawList = DEFAULT_ZONES;
  }

  return rawList.map((z) => {
    const floorPoly = z.polygonNorm.map(normToFloor);
    const bounds = polygonBounds(floorPoly);
    return {
      ...z,
      floorPoly,
      bounds,
    };
  });
}

function makeZoneBadgeTexture(name, count, density, los, status) {
  const canvas = document.createElement('canvas');
  canvas.width = 680;
  canvas.height = 204;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  const palette = STATUS_PALETTE[status] || STATUS_PALETTE.NORMAL;
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // High-contrast deep obsidian plate
  ctx.fillStyle = 'rgba(4, 9, 22, 0.94)';
  ctx.strokeStyle = palette.accent;
  ctx.lineWidth = 5;
  ctx.beginPath();
  if (typeof ctx.roundRect === 'function') {
    ctx.roundRect(8, 8, 664, 188, 20);
  } else {
    ctx.rect(8, 8, 664, 188);
  }
  ctx.fill();
  ctx.stroke();

  // Status dot
  ctx.fillStyle = palette.hex;
  ctx.beginPath();
  ctx.arc(40, 58, 12, 0, Math.PI * 2);
  ctx.fill();

  // Status badge pill on top right
  const badgeText = String(status || 'NORMAL');
  ctx.fillStyle = status === 'CRITICAL' ? 'rgba(239,68,68,0.28)' : status === 'WARNING' ? 'rgba(245,158,11,0.26)' : 'rgba(16,185,129,0.24)';
  ctx.strokeStyle = palette.hex;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  if (typeof ctx.roundRect === 'function') {
    ctx.roundRect(506, 28, 142, 46, 10);
  } else {
    ctx.rect(506, 28, 142, 46);
  }
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = '#f8fafc';
  ctx.font = 'bold 22px monospace';
  ctx.textAlign = 'center';
  ctx.fillText(badgeText, 577, 59);
  ctx.textAlign = 'left';

  // Zone Title (crisp large text)
  ctx.fillStyle = '#ffffff';
  ctx.font = 'bold 34px Inter, system-ui, sans-serif';
  const shortName = String(name || 'ZONE').slice(0, 24);
  ctx.fillText(shortName, 66, 68);

  // Divider accent line
  ctx.fillStyle = 'rgba(148, 163, 184, 0.28)';
  ctx.fillRect(28, 96, 624, 2);

  // Telemetry line (high-contrast bright cyan/amber/rose)
  ctx.fillStyle = palette.accent;
  ctx.font = 'bold 30px monospace';
  ctx.fillText(`${count} PAX  •  ${Number(density || 0).toFixed(2)} p/m²  •  LOS-${los}`, 28, 152);

  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  texture.minFilter = THREE.LinearFilter;
  return texture;
}

function makeMedicalBadgeTexture(trackId, durationSec) {
  const canvas = document.createElement('canvas');
  canvas.width = 560;
  canvas.height = 148;
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = 'rgba(42, 6, 36, 0.95)';
  ctx.strokeStyle = '#f43f5e';
  ctx.lineWidth = 5;
  ctx.beginPath();
  if (typeof ctx.roundRect === 'function') {
    ctx.roundRect(8, 8, 544, 132, 18);
  } else {
    ctx.rect(8, 8, 544, 132);
  }
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = '#fb7185';
  ctx.font = 'bold 34px Inter, system-ui, sans-serif';
  ctx.fillText('PERSON DOWN', 32, 60);

  ctx.fillStyle = '#fdf2f8';
  ctx.font = 'bold 26px monospace';
  ctx.fillText(`MEDICAL ALERT • #${trackId} • ${Number(durationSec || 0).toFixed(1)}s`, 32, 110);

  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  texture.minFilter = THREE.LinearFilter;
  return texture;
}

function MedicalBeacon3D({ fallen }) {
  const ringRef = useRef(null);
  const pillarRef = useRef(null);
  const [x, z] = useMemo(() => normToFloor(fallen?.center_norm || [0.5, 0.5]), [fallen?.center_norm]);
  const badgeTex = useMemo(
    () => makeMedicalBadgeTexture(fallen?.track_id ?? 0, fallen?.duration_sec ?? 3.0),
    [fallen?.track_id, fallen?.duration_sec]
  );

  useEffect(() => () => {
    if (badgeTex) badgeTex.dispose();
  }, [badgeTex]);

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    if (ringRef.current) {
      const p = (t * 1.1) % 1;
      const s = 0.5 + p * 2.4;
      ringRef.current.scale.set(s, s, 1);
      ringRef.current.material.opacity = (1 - p) * 0.85;
    }
    if (pillarRef.current) {
      pillarRef.current.rotation.y = t * 2.2;
      pillarRef.current.material.opacity = 0.55 + 0.3 * Math.abs(Math.sin(t * 6.0));
    }
  });

  return (
    <group position={[x, 0.12, z]}>
      <mesh ref={ringRef} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.48, 0.68, 24]} />
        <meshBasicMaterial color="#e879f9" transparent opacity={0.8} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>
      <mesh ref={pillarRef} position={[0, 1.3, 0]}>
        <cylinderGeometry args={[0.16, 0.28, 2.6, 8, 1, true]} />
        <meshBasicMaterial color="#f43f5e" transparent opacity={0.7} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>
      {badgeTex && (
        <sprite position={[0, 3.15, 0]} scale={[4.4, 1.16, 1]}>
          <spriteMaterial map={badgeTex} transparent depthWrite={false} />
        </sprite>
      )}
    </group>
  );
}

function ZoneVolume3D({ zone, index = 0 }) {
  const wallRef = useRef(null);
  const shock1Ref = useRef(null);
  const shock2Ref = useRef(null);
  const beaconRef = useRef(null);

  const palette = STATUS_PALETTE[zone.status] || STATUS_PALETTE.NORMAL;
  const isCritical = zone.status === 'CRITICAL';
  const isWarning = zone.status === 'WARNING';
  const wallHeight = isCritical ? 1.55 : isWarning ? 1.15 : 0.78;

  const { padGeo, wallGeo, bottomLineObj, topLineObj } = useMemo(() => {
    const poly = zone.floorPoly;
    const shape = new THREE.Shape();
    poly.forEach(([x, z], idx) => {
      // Rotate -PI/2 around X maps (x, y) -> (x, -y)
      if (idx === 0) shape.moveTo(x, -z);
      else shape.lineTo(x, -z);
    });
    shape.closePath();

    const pad = new THREE.ExtrudeGeometry(shape, { depth: 0.08, bevelEnabled: false });

    // Holographic vertical boundary wall along polygon perimeter
    const wallVerts = [];
    const bottomPts = [];
    const topPts = [];
    for (let i = 0; i < poly.length; i += 1) {
      const [x1, z1] = poly[i];
      const [x2, z2] = poly[(i + 1) % poly.length];
      wallVerts.push(x1, 0, z1, x2, 0, z2, x2, wallHeight, z2);
      wallVerts.push(x1, 0, z1, x2, wallHeight, z2, x1, wallHeight, z1);
      bottomPts.push(new THREE.Vector3(x1, 0.09, z1));
      topPts.push(new THREE.Vector3(x1, wallHeight, z1));
    }
    bottomPts.push(bottomPts[0].clone());
    topPts.push(topPts[0].clone());

    const wall = new THREE.BufferGeometry();
    wall.setAttribute('position', new THREE.Float32BufferAttribute(wallVerts, 3));
    wall.computeVertexNormals();

    const bLine = new THREE.BufferGeometry().setFromPoints(bottomPts);
    const tLine = new THREE.BufferGeometry().setFromPoints(topPts);
    const bMat = new THREE.LineBasicMaterial({ color: palette.accent, transparent: true, opacity: 0.95 });
    const tMat = new THREE.LineBasicMaterial({ color: palette.hex, transparent: true, opacity: 0.85 });
    return {
      padGeo: pad,
      wallGeo: wall,
      bottomLineObj: new THREE.Line(bLine, bMat),
      topLineObj: new THREE.Line(tLine, tMat),
    };
  }, [zone.floorPoly, wallHeight, palette.accent, palette.hex]);

  useEffect(() => {
    return () => {
      padGeo.dispose();
      wallGeo.dispose();
      bottomLineObj.geometry.dispose();
      bottomLineObj.material.dispose();
      topLineObj.geometry.dispose();
      topLineObj.material.dispose();
    };
  }, [padGeo, wallGeo, bottomLineObj, topLineObj]);

  const badgeTex = useMemo(
    () => makeZoneBadgeTexture(zone.name, zone.person_count, zone.density_ppm2, zone.los_grade, zone.status),
    [zone.name, zone.person_count, zone.density_ppm2, zone.los_grade, zone.status]
  );

  useEffect(() => {
    return () => {
      if (badgeTex) badgeTex.dispose();
    };
  }, [badgeTex]);

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    if (wallRef.current) {
      const pulse = isCritical ? 0.16 * Math.sin(t * 6.5) : isWarning ? 0.1 * Math.sin(t * 3.8) : 0.04 * Math.sin(t * 1.8);
      wallRef.current.opacity = Math.max(0.08, palette.wallOpacity + pulse);
    }
    if (isCritical) {
      if (shock1Ref.current) {
        const p1 = (t * 0.9) % 1;
        const s1 = 0.4 + p1 * 3.2;
        shock1Ref.current.scale.set(s1, s1, 1);
        shock1Ref.current.material.opacity = (1 - p1) * 0.72;
      }
      if (shock2Ref.current) {
        const p2 = (t * 0.9 + 0.5) % 1;
        const s2 = 0.4 + p2 * 3.2;
        shock2Ref.current.scale.set(s2, s2, 1);
        shock2Ref.current.material.opacity = (1 - p2) * 0.72;
      }
      if (beaconRef.current) {
        const bp = 1 + 0.18 * Math.sin(t * 7.5);
        beaconRef.current.scale.set(bp, 1 + 0.25 * Math.sin(t * 5), bp);
        beaconRef.current.material.opacity = 0.45 + 0.35 * Math.abs(Math.sin(t * 6));
      }
    }
  });

  const { cx, cz } = zone.bounds;

  return (
    <group>
      {/* Translucent 3D Extruded Floor Zone */}
      <mesh geometry={padGeo} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
        <meshStandardMaterial
          color={palette.hex}
          emissive={palette.hex}
          emissiveIntensity={isCritical ? 0.95 : isWarning ? 0.55 : 0.35}
          transparent
          opacity={palette.floorOpacity}
          roughness={0.35}
          metalness={0.2}
        />
      </mesh>

      {/* Holographic Boundary Wall */}
      <mesh geometry={wallGeo}>
        <meshBasicMaterial
          ref={wallRef}
          color={palette.accent}
          transparent
          opacity={palette.wallOpacity}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>

      {/* Neon Perimeter Edge Rings */}
      <primitive object={bottomLineObj} />
      <primitive object={topLineObj} />

      {/* Critical Volumetric Shockwave + Pulsing Beacon */}
      {isCritical && (
        <group position={[cx, 0.11, cz]}>
          <mesh ref={shock1Ref} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.72, 0.92, 48]} />
            <meshBasicMaterial color="#ef4444" transparent opacity={0.65} side={THREE.DoubleSide} depthWrite={false} />
          </mesh>
          <mesh ref={shock2Ref} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[0.72, 0.92, 48]} />
            <meshBasicMaterial color="#fb7185" transparent opacity={0.65} side={THREE.DoubleSide} depthWrite={false} />
          </mesh>
          <mesh ref={beaconRef} position={[0, 1.4, 0]}>
            <cylinderGeometry args={[0.12, 0.28, 2.8, 16, 1, true]} />
            <meshBasicMaterial color="#ef4444" transparent opacity={0.6} side={THREE.DoubleSide} depthWrite={false} />
          </mesh>
        </group>
      )}

      {/* Floating High-Contrast Holographic Sprite Plaque */}
      {badgeTex && (
        <sprite position={[cx, wallHeight + 1.15 + (index % 2) * 0.55, cz]} scale={[5.2, 1.56, 1]}>
          <spriteMaterial map={badgeTex} transparent depthWrite={false} />
        </sprite>
      )}
    </group>
  );
}

const MAX_AGENTS = 90;

function CrowdAgents3D({ zones, totalCount, avgVelocity, entropy, riskLevel }) {
  const bodyMeshRef = useRef(null);
  const ringMeshRef = useRef(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const colorTmp = useMemo(() => new THREE.Color(), []);

  const agentsRef = useRef(null);
  if (!agentsRef.current) {
    agentsRef.current = Array.from({ length: MAX_AGENTS }, (_, i) => ({
      x: ((i % 15) - 7) * 0.9,
      z: (Math.floor(i / 15) - 2.5) * 1.4,
      angle: (i * 2.39996) % (Math.PI * 2),
      phase: i * 0.67,
      speedBias: 0.7 + ((i * 17) % 10) / 15,
      zoneIdx: 0,
    }));
  }

  // Reassign agent home zones whenever zone counts update
  useEffect(() => {
    const agents = agentsRef.current;
    if (!agents || zones.length === 0) return;

    const targetActive = Math.min(MAX_AGENTS, Math.max(6, Math.round(totalCount || 18)));
    const zoneTotal = zones.reduce((acc, z) => acc + Math.max(0, z.person_count || 0), 0);

    let cursor = 0;
    zones.forEach((z, zi) => {
      const share =
        zoneTotal > 0
          ? Math.round((Math.max(0, z.person_count || 0) / zoneTotal) * targetActive)
          : Math.round(targetActive / zones.length);
      for (let k = 0; k < share && cursor < MAX_AGENTS; k += 1) {
        const ag = agents[cursor];
        if (ag.zoneIdx !== zi || !pointInPolygon2D(ag.x, ag.z, z.floorPoly)) {
          const [sx, sz] = samplePointInPolygon(z.floorPoly, z.bounds, cursor + zi * 13);
          ag.x = sx;
          ag.z = sz;
          ag.zoneIdx = zi;
        }
        cursor += 1;
      }
    });

    while (cursor < MAX_AGENTS) {
      const zi = cursor % zones.length;
      const z = zones[zi];
      const ag = agents[cursor];
      if (!pointInPolygon2D(ag.x, ag.z, z.floorPoly)) {
        const [sx, sz] = samplePointInPolygon(z.floorPoly, z.bounds, cursor);
        ag.x = sx;
        ag.z = sz;
      }
      ag.zoneIdx = zi;
      cursor += 1;
    }
  }, [zones, totalCount]);

  useFrame(({ clock }, delta) => {
    const dt = Math.min(0.05, delta);
    const t = clock.getElapsedTime();
    const agents = agentsRef.current;
    const bodyMesh = bodyMeshRef.current;
    const ringMesh = ringMeshRef.current;
    if (!agents || !bodyMesh || !ringMesh) return;

    const activeCount = Math.min(MAX_AGENTS, Math.max(6, Math.round(totalCount || 18)));
    const speedFactor = Math.min(3.5, Math.max(0.35, Number(avgVelocity || 0.9) * 1.15));
    const chaos = Math.min(1, Math.max(0.05, Number(entropy || 0.2)));

    for (let i = 0; i < MAX_AGENTS; i += 1) {
      const ag = agents[i];
      if (i >= activeCount) {
        dummy.position.set(0, -10, 0);
        dummy.scale.set(0.001, 0.001, 0.001);
        dummy.updateMatrix();
        bodyMesh.setMatrixAt(i, dummy.matrix);
        ringMesh.setMatrixAt(i, dummy.matrix);
        continue;
      }

      const z = zones[ag.zoneIdx % Math.max(1, zones.length)];
      // High entropy induces rapid directional angular drift; low entropy keeps laminar transit
      const turnNoise = Math.sin(t * (2.2 + chaos * 5.0) + ag.phase) * chaos * 3.8;
      ag.angle += turnNoise * dt;

      const step = speedFactor * ag.speedBias * dt * 1.25;
      const nx = ag.x + Math.cos(ag.angle) * step;
      const nz = ag.z + Math.sin(ag.angle) * step;

      if (z && pointInPolygon2D(nx, nz, z.floorPoly)) {
        ag.x = nx;
        ag.z = nz;
      } else if (z) {
        // Steer cleanly back toward zone centroid
        const toCx = Math.atan2(z.bounds.cz - ag.z, z.bounds.cx - ag.x);
        ag.angle = toCx + (Math.sin(t + ag.phase) * 0.45);
        ag.x += Math.cos(ag.angle) * step * 0.9;
        ag.z += Math.sin(ag.angle) * step * 0.9;
      }

      const zoneStatus = z?.status || riskLevel || 'NORMAL';
      const bob = 0.06 * Math.sin(t * (zoneStatus === 'CRITICAL' ? 7 : 3) + ag.phase);
      const pillarH = zoneStatus === 'CRITICAL' ? 1.12 : zoneStatus === 'WARNING' ? 0.94 : 0.8;

      dummy.position.set(ag.x, pillarH * 0.5 + 0.08 + bob, ag.z);
      dummy.rotation.set(0, -ag.angle, 0);
      dummy.scale.set(1, pillarH, 1);
      dummy.updateMatrix();
      bodyMesh.setMatrixAt(i, dummy.matrix);

      dummy.position.set(ag.x, 0.11, ag.z);
      dummy.rotation.set(-Math.PI / 2, 0, t * 1.5 + ag.phase);
      const ringScale = zoneStatus === 'CRITICAL' ? 1.35 + 0.25 * Math.sin(t * 7 + ag.phase) : 1.0;
      dummy.scale.set(ringScale, ringScale, 1);
      dummy.updateMatrix();
      ringMesh.setMatrixAt(i, dummy.matrix);

      const hex =
        zoneStatus === 'CRITICAL'
          ? '#ef4444'
          : zoneStatus === 'WARNING'
          ? '#f59e0b'
          : i % 3 === 0
          ? '#22d3ee'
          : '#10b981';
      colorTmp.set(hex);
      bodyMesh.setColorAt(i, colorTmp);
      ringMesh.setColorAt(i, colorTmp);
    }

    bodyMesh.instanceMatrix.needsUpdate = true;
    ringMesh.instanceMatrix.needsUpdate = true;
    if (bodyMesh.instanceColor) bodyMesh.instanceColor.needsUpdate = true;
    if (ringMesh.instanceColor) ringMesh.instanceColor.needsUpdate = true;
  });

  useEffect(() => {
    const bodyGeo = bodyMeshRef.current?.geometry;
    const bodyMat = bodyMeshRef.current?.material;
    const ringGeo = ringMeshRef.current?.geometry;
    const ringMat = ringMeshRef.current?.material;
    return () => {
      bodyGeo?.dispose();
      bodyMat?.dispose();
      ringGeo?.dispose();
      ringMat?.dispose();
    };
  }, []);

  return (
    <group>
      <instancedMesh ref={bodyMeshRef} args={[undefined, undefined, MAX_AGENTS]}>
        <cylinderGeometry args={[0.11, 0.16, 1, 8]} />
        <meshStandardMaterial
          color="#ffffff"
          emissive="#1e293b"
          emissiveIntensity={0.85}
          roughness={0.22}
          metalness={0.65}
        />
      </instancedMesh>
      <instancedMesh ref={ringMeshRef} args={[undefined, undefined, MAX_AGENTS]}>
        <ringGeometry args={[0.2, 0.3, 12]} />
        <meshBasicMaterial color="#ffffff" transparent opacity={0.8} side={THREE.DoubleSide} depthWrite={false} />
      </instancedMesh>
    </group>
  );
}

function VenueStage({ zones, fallenTracks, totalCount, avgVelocity, entropy, riskLevel, autoSweep, resetTick }) {
  const radarRef = useRef(null);
  const controlsRef = useRef(null);
  const { camera } = useThree();

  useEffect(() => {
    if (resetTick === 0) return;
    camera.position.set(0, 10.5, 13.5);
    if (controlsRef.current) {
      controlsRef.current.target.set(0, 0, 0);
      controlsRef.current.update();
    }
  }, [resetTick, camera]);

  const borderLineObj = useMemo(() => {
    const hw = VENUE_W / 2;
    const hd = VENUE_D / 2;
    const geo = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-hw, 0.04, -hd),
      new THREE.Vector3(hw, 0.04, -hd),
      new THREE.Vector3(hw, 0.04, hd),
      new THREE.Vector3(-hw, 0.04, hd),
      new THREE.Vector3(-hw, 0.04, -hd),
    ]);
    const mat = new THREE.LineBasicMaterial({ color: '#22d3ee', transparent: true, opacity: 0.7 });
    return new THREE.Line(geo, mat);
  }, []);

  useEffect(() => () => {
    borderLineObj.geometry.dispose();
    borderLineObj.material.dispose();
  }, [borderLineObj]);

  useFrame((_, delta) => {
    if (radarRef.current) {
      radarRef.current.rotation.z -= delta * 0.45;
    }
  });

  const accentLight = riskLevel === 'CRITICAL' ? '#ef4444' : riskLevel === 'HIGH' ? '#f97316' : '#06b6d4';

  return (
    <>
      <color attach="background" args={['#050811']} />
      <fog attach="fog" args={['#050811', 18, 44]} />

      <ambientLight intensity={0.75} />
      <directionalLight position={[8, 16, 10]} intensity={1.3} color="#e0f2fe" />
      <pointLight position={[0, 6, 0]} intensity={1.8} distance={24} color={accentLight} />

      {/* Obsidian metallic venue deck */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}>
        <planeGeometry args={[VENUE_W + 2, VENUE_D + 2]} />
        <meshStandardMaterial color="#070d1b" metalness={0.65} roughness={0.42} />
      </mesh>

      <gridHelper args={[20, 26, '#0e7490', '#0f1f3a']} position={[0, 0.005, 0]} />

      {/* Holographic Outer Perimeter */}
      <primitive object={borderLineObj} />

      {/* Floor Radar Sweep */}
      <mesh ref={radarRef} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.015, 0]}>
        <ringGeometry args={[3.6, 4.4, 48, 1, 0, Math.PI * 0.55]} />
        <meshBasicMaterial color="#22d3ee" transparent opacity={0.14} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>

      {/* 3D Extruded Danger Zones */}
      {zones.map((z, idx) => (
        <ZoneVolume3D key={z.zone_id} zone={z} index={idx} />
      ))}

      {/* Medical Emergency PERSON DOWN Beacons */}
      {fallenTracks.map((ft) => (
        <MedicalBeacon3D key={`med-${ft.track_id}`} fallen={ft} />
      ))}

      {/* Live 3D Crowd Markers */}
      <CrowdAgents3D
        zones={zones}
        totalCount={totalCount}
        avgVelocity={avgVelocity}
        entropy={entropy}
        riskLevel={riskLevel}
      />

      <OrbitControls
        ref={controlsRef}
        enableDamping
        dampingFactor={0.07}
        maxPolarAngle={Math.PI / 2.15}
        minDistance={6.5}
        maxDistance={28}
        autoRotate={autoSweep}
        autoRotateSpeed={0.85}
      />
    </>
  );
}

function Tactical2DFallback({ zones, totalCount, avgVelocity, entropy }) {
  return (
    <div className="w-full h-full flex flex-col items-center justify-center p-4 bg-[#050811]">
      <svg viewBox="-9 -6 18 12" className="w-full h-full max-h-[340px]">
        <defs>
          <pattern id="grid2d" width="1" height="1" patternUnits="userSpaceOnUse">
            <path d="M 1 0 L 0 0 0 1" fill="none" stroke="#1e293b" strokeWidth="0.04" />
          </pattern>
        </defs>
        <rect x="-8" y="-5" width="16" height="10" fill="url(#grid2d)" stroke="#0891b2" strokeWidth="0.08" />
        {zones.map((z) => {
          const palette = STATUS_PALETTE[z.status] || STATUS_PALETTE.NORMAL;
          const pts = z.floorPoly.map(([x, zc]) => `${x.toFixed(2)},${zc.toFixed(2)}`).join(' ');
          return (
            <g key={z.zone_id}>
              <polygon points={pts} fill={palette.hex} fillOpacity="0.18" stroke={palette.accent} strokeWidth="0.09" />
              <text x={z.bounds.cx} y={z.bounds.cz} textAnchor="middle" fill="#e2e8f0" fontSize="0.45" fontFamily="monospace">
                {z.name} ({z.person_count})
              </text>
            </g>
          );
        })}
      </svg>
      <div className="text-[11px] font-mono text-cyan-300/80 mt-2">
        2D Spatial Fallback Active • {totalCount} pax • {Number(avgVelocity || 0).toFixed(2)} m/s • H={Number(entropy || 0).toFixed(2)}
      </div>
    </div>
  );
}

export default function SpatialCrowdTwin({
  telemetry,
  activeCamera,
  compact = false,
  onToggleFocus,
  isPrimary = true,
}) {
  const [autoSweep, setAutoSweep] = useState(true);
  const [resetTick, setResetTick] = useState(0);
  const [webglAvailable, setWebglAvailable] = useState(true);

  useEffect(() => {
    try {
      const testCanvas = document.createElement('canvas');
      const gl = testCanvas.getContext('webgl2') || testCanvas.getContext('webgl');
      setWebglAvailable(Boolean(gl));
    } catch {
      setWebglAvailable(false);
    }
  }, []);

  const zones = useMemo(() => normalizeZones(telemetry, activeCamera), [telemetry, activeCamera]);
  const fallenTracks = useMemo(
    () => (Array.isArray(telemetry?.fallen_tracks) ? telemetry.fallen_tracks : []),
    [telemetry?.fallen_tracks]
  );
  const totalCount = Number(telemetry?.person_count ?? 24);
  const avgVelocity = Number(telemetry?.motion?.mean_speed_mps ?? 1.05);
  const entropy = Number(telemetry?.motion?.angular_entropy ?? 0.22);
  const riskLevel = telemetry?.risk_level || 'LOW';

  return (
    <div className="relative w-full h-full flex flex-col">
      {/* Top 3D Twin Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-cyan-500/20">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-cyan-500/15 border border-cyan-500/45 text-xs font-mono font-bold text-cyan-200">
            <Box className="w-3.5 h-3.5" /> 3D DIGITAL TWIN
          </span>
          <span className="text-sm font-bold text-white truncate">
            {telemetry?.camera_name || activeCamera?.name || 'Venue Spatial Stage'}
          </span>
          {!compact && (
            <span className="hidden sm:inline text-xs font-mono text-slate-300">
              • {zones.length} holographic zones
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 text-xs font-mono">
          <button
            type="button"
            onClick={() => setAutoSweep((s) => !s)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border transition ${
              autoSweep
                ? 'bg-cyan-500/20 border-cyan-400/55 text-cyan-100'
                : 'bg-slate-900/80 border-slate-700 text-slate-300 hover:text-white'
            }`}
            title="Toggle automatic cinematic orbit"
          >
            <Orbit className="w-3.5 h-3.5" /> {autoSweep ? 'Auto-Sweep' : 'Manual Orbit'}
          </button>
          <button
            type="button"
            onClick={() => setResetTick((t) => t + 1)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-700 bg-slate-900/80 text-slate-200 hover:text-white transition"
            title="Reset 3D camera"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          {typeof onToggleFocus === 'function' && (
            <button
              type="button"
              onClick={onToggleFocus}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-cyan-500/40 bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-200 transition"
              title="Swap primary stage between 3D Spatial Twin and Live CCTV Feed"
            >
              <Maximize2 className="w-3.5 h-3.5" /> {isPrimary ? 'Swap to CCTV' : 'Expand 3D'}
            </button>
          )}
        </div>
      </div>

      {/* 3D Canvas Viewport */}
      <div
        className={`relative mt-2.5 rounded-lg overflow-hidden bg-[#050811] border border-cyan-500/20 flex-1 ${
          compact ? 'min-h-[210px]' : 'min-h-[340px] lg:min-h-[420px]'
        }`}
      >
        <ErrorBoundary
          compact
          title="3D Spatial Viewport Fallback"
        >
          {webglAvailable ? (
            <Canvas
              dpr={[1, 1.5]}
              shadows={false}
              camera={{ position: [0, 10.5, 13.5], fov: 44, near: 0.1, far: 120 }}
              gl={{ antialias: true, alpha: true, powerPreference: 'low-power' }}
            >
              <VenueStage
                zones={zones}
                fallenTracks={fallenTracks}
                totalCount={totalCount}
                avgVelocity={avgVelocity}
                entropy={entropy}
                riskLevel={riskLevel}
                autoSweep={autoSweep}
                resetTick={resetTick}
              />
            </Canvas>
          ) : (
            <Tactical2DFallback zones={zones} totalCount={totalCount} avgVelocity={avgVelocity} entropy={entropy} />
          )}
        </ErrorBoundary>

        {/* Bottom-left live spatial telemetry overlay */}
        <div className="pointer-events-none absolute bottom-2.5 left-2.5 flex flex-wrap items-center gap-2.5 px-3 py-1.5 rounded-lg bg-[#050811]/90 backdrop-blur-md border border-cyan-500/35 text-xs font-mono text-slate-200">
          <span className="inline-flex items-center gap-1.5 text-cyan-300 font-semibold">
            <Compass className="w-3.5 h-3.5" /> ORBIT / ZOOM / PAN
          </span>
          <span>•</span>
          <span>
            AGENTS: <strong className="text-white"><AnimatedNumber value={totalCount} /></strong>
          </span>
          <span>•</span>
          <span>
            VEL: <strong className="text-emerald-300"><AnimatedNumber value={avgVelocity} decimals={2} suffix=" m/s" /></strong>
          </span>
          <span>•</span>
          <span>
            ENTROPY: <strong className="text-amber-300"><AnimatedNumber value={entropy * 100} decimals={1} suffix="%" /></strong>
          </span>
        </div>
      </div>
    </div>
  );
}
