import * as THREE from "three";

/**
 * AAA Anime Action Cinematic Camera Rig (One-Writer Architecture).
 * Combines engineering patterns from:
 * - yomotsu/camera-controls (damped spherical dolly, Dolly vs FOV zoom separation, anti-clip push-in)
 * - nytimes/three-story-controls (semantic shot overrides: domain_clash, counter_parry, sky_orb, smash_cut)
 * - One-Writer Trauma^2 Game-Feel (harmonic pitch/yaw/roll shake + Dutch angle + 2-target perpendicular framing)
 */
export class CinematicCameraRig {
  constructor(camera, controls) {
    this.camera = camera;
    this.controls = controls;

    this.baseFov = camera.fov || 50;
    this.currentFov = this.baseFov;
    this.targetFov = this.baseFov;

    this.trauma = 0;
    this.dutchRoll = 0;
    this.targetDutchRoll = 0;
    this.orbitAngle = 0.28;
    this.orbitSide = 1;

    // Active semantic shot override
    this.shotKind = "duel_framing";
    this.shotRemaining = 0;
    this.shotFocus = new THREE.Vector3(0, 3.0, 0);
    this.shotDesiredPos = new THREE.Vector3(0, 8.0, 22.0);

    // Event deduplication cursors
    this._lastTacticalKey = "";
    this._lastRuleKey = "";

    // Scratch vectors (zero per-frame GC)
    this._vMid = new THREE.Vector3();
    this._vAxis = new THREE.Vector3();
    this._vPerp = new THREE.Vector3();
    this._vDesired = new THREE.Vector3();
    this._vFocus = new THREE.Vector3();
    this._vRay = new THREE.Vector3();
    this._vUp = new THREE.Vector3(0, 1, 0);
    this._shakeEuler = new THREE.Euler(0, 0, 0, "YXZ");
  }

  addTrauma(amount = 0.35) {
    this.trauma = Math.min(1.0, this.trauma + Math.max(0, amount));
  }

  triggerShot(kind, { duration = 1.2, focus = null, fov = null, dutch = 0, trauma = 0 } = {}) {
    this.shotKind = kind;
    this.shotRemaining = Math.max(this.shotRemaining, duration);
    if (focus) this.shotFocus.copy(focus);
    if (fov !== null) this.targetFov = fov;
    this.targetDutchRoll = dutch;
    if (trauma > 0) this.addTrauma(trauma);
  }

  _inspectStateEvents(state) {
    if (!state) return;

    // 1) Inspect latest tactical combat events (Counter / Parry / Punish / Overwhelming Kill)
    const tlog = state.tactical_log;
    if (Array.isArray(tlog) && tlog.length > 0) {
      const last = tlog[tlog.length - 1];
      const key = `${last.t}:${last.kind}:${last.text}`;
      if (key !== this._lastTacticalKey) {
        this._lastTacticalKey = key;
        if (last.kind === "overwhelming_kill") {
          this.triggerShot("smash_cut", { duration: 1.45, fov: 39, dutch: 0.12 * this.orbitSide, trauma: 0.85 });
          this.orbitSide *= -1;
        } else if (last.kind === "counter" || last.kind === "punish") {
          this.triggerShot("counter_parry", { duration: 0.85, fov: 43, dutch: 0.08 * this.orbitSide, trauma: 0.48 });
          this.orbitSide *= -1;
        }
      }
    }

    // 2) Inspect latest 100-rule Vector Clash events (R01 Cancel / R03 Breakthrough / R05 Fusion)
    const recentRules = state.vector_rules?.recent;
    if (Array.isArray(recentRules) && recentRules.length > 0) {
      const lastR = recentRules[recentRules.length - 1];
      const rkey = `${lastR.t}:${lastR.rule}:${lastR.outcome}`;
      if (rkey !== this._lastRuleKey) {
        this._lastRuleKey = rkey;
        if (lastR.outcome === "cancelled" || lastR.outcome === "fused_singularity") {
          this.triggerShot("vector_clash", { duration: 1.25, fov: 41, dutch: -0.09 * this.orbitSide, trauma: 0.72 });
        } else {
          this.addTrauma(0.35);
        }
      }
    }
  }

  _pushOutOfBuildings(focus, desiredPos, buildings) {
    if (!Array.isArray(buildings) || buildings.length === 0) return desiredPos;
    this._vRay.copy(desiredPos).sub(focus);
    const totalDist = this._vRay.length();
    if (totalDist < 1.0) return desiredPos;

    // Sample 4 points along focus -> camera ray against scaled skyscraper footprints
    for (const b of buildings) {
      const bp = b.pos;
      const bs = b.size;
      if (!bp || !bs) continue;
      let cx = bp[0];
      let cz = bp[2];
      const radial = Math.hypot(cx, cz);
      if (radial > 18 && radial < 52) {
        const push = 12.0 / Math.max(1.0, radial);
        cx += cx * push;
        cz += cz * push;
      }
      const hw = Math.max(16.0, bs[0] * 1.35) * 0.5 + 2.2;
      const hd = Math.max(16.0, bs[2] * 1.35) * 0.5 + 2.2;
      const bh = Math.max(64.0, bs[1] * 2.15) + 2.0;

      if (
        desiredPos.y < bh &&
        Math.abs(desiredPos.x - cx) < hw &&
        Math.abs(desiredPos.z - cz) < hd
      ) {
        // Pull camera inward toward focus until outside building AABB
        for (let frac = 0.85; frac >= 0.35; frac -= 0.12) {
          const tx = focus.x + this._vRay.x * frac;
          const ty = focus.y + this._vRay.y * frac;
          const tz = focus.z + this._vRay.z * frac;
          if (Math.abs(tx - cx) >= hw || Math.abs(tz - cz) >= hd || ty >= bh) {
            desiredPos.set(tx, Math.max(2.6, ty), tz);
            break;
          }
        }
      }
    }
    return desiredPos;
  }

  update(dt, state, { cameraMode = "cinematic", now = performance.now(), domainWide = false, impactClose = false } = {}) {
    if (!state?.actors?.length) return false;
    this._inspectStateEvents(state);

    // Decay semantic shot timer & trauma
    if (this.shotRemaining > 0) {
      this.shotRemaining = Math.max(0, this.shotRemaining - dt);
      if (this.shotRemaining <= 0) {
        this.shotKind = "duel_framing";
        this.targetFov = this.baseFov;
        this.targetDutchRoll = 0;
      }
    }
    this.trauma = Math.max(0, this.trauma - dt * 1.45);

    // Only own full camera pose in "cinematic" mode; in orbit/fixed/player just apply subtle trauma/FOV recovery
    if (cameraMode !== "cinematic") {
      this._applyLensAndTrauma(dt, now);
      return false;
    }

    const actors = state.actors;
    const a0 = actors[0];
    const a1 = actors.length >= 2 ? actors[1] : actors[0];
    const hasMahoraga = actors.some((a) => a.preset === "mahoraga");

    // 1) Fighting-Game 2-Target Midpoint & Perpendicular Axis
    this._vMid.set(
      (a0.pos[0] + a1.pos[0]) * 0.5,
      Math.max(0, (a0.pos[1] + a1.pos[1]) * 0.5) + (hasMahoraga ? 3.2 : 2.3),
      (a0.pos[2] + a1.pos[2]) * 0.5,
    );

    const dx = a1.pos[0] - a0.pos[0];
    const dz = a1.pos[2] - a0.pos[2];
    const sep = Math.hypot(dx, dz);

    if (sep > 0.6) {
      this._vAxis.set(dx / sep, 0, dz / sep);
      // Perpendicular hero framing vector (slightly angled 22 deg for 3D depth)
      this._vPerp.set(-this._vAxis.z * this.orbitSide, 0, this._vAxis.x * this.orbitSide);
      this.orbitAngle += dt * 0.14;
      const drift = Math.sin(this.orbitAngle) * 0.32;
      this._vPerp.applyAxisAngle(this._vUp, drift).normalize();
    } else {
      this.orbitAngle += dt * 0.25;
      this._vPerp.set(Math.sin(this.orbitAngle), 0, Math.cos(this.orbitAngle));
    }

    // 2) Semantic Shot Framing (Domain Clash / Sky Limitless Orbs / Counter Parry / Default Duel)
    const isDomainClash = (state.domains?.length || 0) >= 2 || domainWide;
    const orbs = state.director?.limitless_orbs || [];
    const skyOrb = orbs.find((o) => o.kind === "blue_persistent" || o.kind === "unlimited_purple");

    let desiredDist = THREE.MathUtils.clamp(sep * 1.12 + (hasMahoraga ? 12.5 : 9.8), 13.5, 42.0);
    let desiredHeight = hasMahoraga ? 7.8 : 5.8;
    this._vFocus.copy(this._vMid);

    if (isDomainClash) {
      // Monumental low-angle wide hero shot framing both domains + 116m Shibuya skyline
      desiredDist = Math.max(desiredDist + 10.5, 28.0);
      desiredHeight = 4.6;
      this._vFocus.y += 4.2;
      this.targetFov = 60;
      this.targetDutchRoll = 0.03 * Math.sin(now * 0.0012);
    } else if (skyOrb) {
      // Tilt upward to frame hovering Blue / Unlimited Purple + fighters below
      this._vFocus.lerp(new THREE.Vector3(skyOrb.pos[0], skyOrb.pos[1] * 0.65, skyOrb.pos[2]), 0.45);
      desiredDist = Math.max(desiredDist + 4.0, 22.0);
      desiredHeight = 4.2;
      this.targetFov = 56;
    } else if (this.shotKind === "counter_parry" || this.shotKind === "vector_clash" || impactClose) {
      desiredDist = Math.max(10.2, desiredDist * 0.62);
      desiredHeight = 3.6;
    } else if (this.shotKind === "smash_cut") {
      desiredDist = Math.max(9.2, desiredDist * 0.55);
      desiredHeight = 2.6;
    } else {
      this.targetFov = this.baseFov + THREE.MathUtils.clamp((sep - 12) * 0.25, 0, 7);
    }

    this._vDesired
      .copy(this._vFocus)
      .addScaledVector(this._vPerp, desiredDist)
      .add(new THREE.Vector3(0, desiredHeight, 0));

    // 3) Anti-Clip Skyscraper Push-In
    this._pushOutOfBuildings(this._vFocus, this._vDesired, state.buildings);
    this._vDesired.y = Math.max(2.2, this._vDesired.y);

    // 4) Critically-Damped Smooth Tracking
    const posSpeed = (this.shotKind === "smash_cut" || this.shotKind === "counter_parry") ? 11.5 : 4.2;
    const focusSpeed = (this.shotKind === "smash_cut" || this.shotKind === "counter_parry") ? 14.0 : 6.4;
    this.camera.position.lerp(this._vDesired, 1 - Math.exp(-posSpeed * dt));
    this.controls.target.lerp(this._vFocus, 1 - Math.exp(-focusSpeed * dt));
    this.camera.lookAt(this.controls.target);

    this._applyLensAndTrauma(dt, now);
    return true;
  }

  _applyLensAndTrauma(dt, now) {
    // Smooth FOV zoom (Dolly vs FOV separation)
    const nextFov = THREE.MathUtils.lerp(this.currentFov, this.targetFov, 1 - Math.exp(-7.5 * dt));
    if (Math.abs(nextFov - this.currentFov) > 0.02) {
      this.currentFov = nextFov;
      this.camera.fov = nextFov;
      this.camera.updateProjectionMatrix();
    }

    // Smooth Dutch angle + Trauma^2 harmonic rotational shake (zero ugly random teleport jitter!)
    this.dutchRoll = THREE.MathUtils.lerp(this.dutchRoll, this.targetDutchRoll, 1 - Math.exp(-8.0 * dt));
    const shake = this.trauma * this.trauma;
    const t = now * 0.001;
    const pitchOff = shake * 0.045 * (Math.sin(t * 47.0) * 0.6 + Math.cos(t * 73.0) * 0.4);
    const yawOff = shake * 0.045 * (Math.cos(t * 53.0) * 0.6 + Math.sin(t * 67.0) * 0.4);
    const rollOff = this.dutchRoll + shake * 0.065 * Math.sin(t * 61.0);

    if (Math.abs(pitchOff) > 1e-4 || Math.abs(yawOff) > 1e-4 || Math.abs(rollOff) > 1e-4) {
      this.camera.rotateX(pitchOff);
      this.camera.rotateY(yawOff);
      this.camera.rotateZ(rollOff);
    }
  }
}
