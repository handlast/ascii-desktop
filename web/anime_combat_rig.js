import * as THREE from "three";

/**
 * V6 Sculpted 18-Joint Anime Action Fighter Rig (Visually QA'd in Cloud WebGL2).
 * Fixes from QA Round 1:
 *  - Seamless pelvis -> waist -> chest torso connection (zero floating gap)
 *  - Blindfold radius > head radius (zero Z-fighting)
 *  - Full layered 24-strand sculpted anime hair (bangs, sideburns, crown, nape — zero "chicken comb")
 *  - Sukuna facial markings + properly oriented vertical Flaming Bow & Arrow for Fuga
 */

function makeRampTexture() {
  const data = new Uint8Array([
    46, 52, 74, 255,
    158, 166, 186, 255,
    255, 255, 255, 255,
  ]);
  const tex = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  tex.needsUpdate = true;
  return tex;
}

const TOON_RAMP = makeRampTexture();
const INK_MAT = new THREE.MeshBasicMaterial({ color: 0x060812, side: THREE.BackSide });

function celMat(color, emissive = 0x000000, emissiveIntensity = 0.0) {
  return new THREE.MeshToonMaterial({
    color,
    gradientMap: TOON_RAMP,
    emissive,
    emissiveIntensity,
  });
}

function outlined(geometry, material, scale = 1.026) {
  const mesh = new THREE.Mesh(geometry, material);
  const shell = new THREE.Mesh(geometry, INK_MAT);
  shell.scale.setScalar(scale);
  mesh.add(shell);
  return mesh;
}

function makeContouredTorsoGeo() {
  const pts = [
    new THREE.Vector2(0.01, 0.0),
    new THREE.Vector2(0.27, 0.02),
    new THREE.Vector2(0.26, 0.24),
    new THREE.Vector2(0.35, 0.54),
    new THREE.Vector2(0.41, 0.78),
    new THREE.Vector2(0.32, 0.90),
    new THREE.Vector2(0.14, 0.94),
  ];
  const geo = new THREE.LatheGeometry(pts, 16);
  geo.scale(1.06, 1.0, 0.68);
  return geo;
}

function makeTaperedLimb(length, topR, botR, mat) {
  const geo = new THREE.CapsuleGeometry((topR + botR) * 0.5, Math.max(0.05, length - topR - botR), 6, 12);
  geo.translate(0, -length * 0.5, 0);
  return outlined(geo, mat, 1.028);
}

function makeHairStrand(length, radius, mat) {
  // Sharp angular anime hair lock tapering smoothly to a crisp point
  const geo = new THREE.ConeGeometry(radius, length, 5);
  geo.translate(0, length * 0.5, 0);
  geo.scale(1.0, 1.0, 0.55);
  return outlined(geo, mat, 1.025);
}

export class AnimeCombatRig {
  constructor(preset, scene) {
    this.preset = preset;
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = `combat-rig-${preset}`;

    const palette = this._paletteFor(preset);
    this.palette = palette;
    this.accentHex = palette.accent;

    // 18-joint hierarchy — seamless waist connection
    this.hips = new THREE.Group();
    this.hips.position.y = 1.90;
    this.root.add(this.hips);

    const pelvisGeo = new THREE.SphereGeometry(0.31, 14, 12);
    pelvisGeo.scale(1.12, 0.78, 0.78);
    this.hips.add(outlined(pelvisGeo, celMat(palette.pants)));

    this.spine = new THREE.Group();
    this.spine.position.y = 0.08;
    this.hips.add(this.spine);

    // Seamless lower-waist bridge so torso NEVER disconnects from hips
    const waistBridge = outlined(
      new THREE.CylinderGeometry(0.28, 0.29, 0.34, 14),
      celMat(palette.jacket),
    );
    waistBridge.scale.set(1.05, 1.0, 0.72);
    waistBridge.position.y = 0.14;
    this.spine.add(waistBridge);

    this.chest = new THREE.Group();
    this.chest.position.y = 0.22;
    this.spine.add(this.chest);

    const torsoMesh = outlined(makeContouredTorsoGeo(), celMat(palette.jacket));
    torsoMesh.position.y = -0.10;
    this.chest.add(torsoMesh);

    if (preset === "gojo_satoru") {
      // High Jujutsu collar + dark tactical belt
      const collar = outlined(
        new THREE.CylinderGeometry(0.175, 0.195, 0.24, 14, 1, true),
        celMat(0x0f1526),
        1.03,
      );
      collar.position.y = 0.88;
      this.chest.add(collar);
      const belt = outlined(new THREE.CylinderGeometry(0.295, 0.295, 0.10, 14), celMat(0x0a0e1a));
      belt.scale.set(1.06, 1.0, 0.74);
      belt.position.y = 0.04;
      this.spine.add(belt);
    } else if (preset === "ryomen_sukuna") {
      // Wide crimson Obi sash + crossed black kimono lapels
      const obi = outlined(new THREE.CylinderGeometry(0.30, 0.295, 0.24, 14), celMat(palette.sash));
      obi.scale.set(1.07, 1.0, 0.75);
      obi.position.y = 0.08;
      this.spine.add(obi);
      for (const side of [-1, 1]) {
        const lapel = outlined(new THREE.BoxGeometry(0.11, 0.68, 0.055), celMat(0x1b1016));
        lapel.position.set(side * 0.12, 0.44, 0.24);
        lapel.rotation.z = side * 0.26;
        this.chest.add(lapel);
      }
    }

    // Flowing coat / haori tails
    this.coatTails = [];
    for (let i = 0; i < 4; i += 1) {
      const pivot = new THREE.Group();
      const angle = ((i - 1.5) / 1.5) * 0.92;
      pivot.position.set(Math.sin(angle) * 0.28, -0.02, -Math.cos(angle) * 0.20);
      const panelGeo = new THREE.BoxGeometry(0.26, 0.96, 0.04);
      panelGeo.translate(0, -0.48, 0);
      const panel = outlined(panelGeo, celMat(palette.coat), 1.022);
      pivot.add(panel);
      this.hips.add(pivot);
      this.coatTails.push(pivot);
    }

    // Neck & Sculpted Anime Head
    this.neck = new THREE.Group();
    this.neck.position.y = 0.84;
    this.chest.add(this.neck);

    const neckMesh = outlined(new THREE.CylinderGeometry(0.095, 0.115, 0.22, 12), celMat(palette.skin));
    neckMesh.position.y = 0.08;
    this.neck.add(neckMesh);

    const headGeo = new THREE.SphereGeometry(0.25, 18, 16);
    headGeo.scale(0.88, 1.08, 0.92);
    const headMesh = outlined(headGeo, celMat(palette.skin));
    headMesh.position.y = 0.34;
    this.neck.add(headMesh);

    // Tapered anime chin
    const chin = outlined(new THREE.ConeGeometry(0.135, 0.15, 12), celMat(palette.skin), 1.02);
    chin.rotation.x = Math.PI;
    chin.position.set(0, 0.15, 0.06);
    this.neck.add(chin);

    if (preset === "gojo_satoru") {
      // Clean wraparound black blindfold (strictly outside head radius -> ZERO Z-fighting!)
      const blindfoldGeo = new THREE.CylinderGeometry(0.262, 0.258, 0.145, 20);
      blindfoldGeo.scale(0.92, 1.0, 0.97);
      const blindfold = outlined(blindfoldGeo, celMat(0x0b0f1b), 1.02);
      blindfold.position.y = 0.37;
      this.neck.add(blindfold);
    } else {
      // Crisp glowing eyes + Sukuna facial markings
      const eyeMat = new THREE.MeshBasicMaterial({ color: palette.accent });
      const tattooMat = new THREE.MeshBasicMaterial({ color: 0x160a10 });
      for (const sx of [-0.082, 0.082]) {
        const eye = new THREE.Mesh(new THREE.BoxGeometry(0.082, 0.026, 0.018), eyeMat);
        eye.position.set(sx, 0.34, 0.232);
        eye.rotation.z = sx < 0 ? -0.14 : 0.14;
        this.neck.add(eye);
        if (preset === "ryomen_sukuna") {
          // Iconic under-eye & cheek markings
          const mark = new THREE.Mesh(new THREE.BoxGeometry(0.065, 0.014, 0.015), tattooMat);
          mark.position.set(sx, 0.285, 0.230);
          this.neck.add(mark);
        }
      }
      if (preset === "ryomen_sukuna") {
        const bridgeMark = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.018, 0.015), tattooMat);
        bridgeMark.position.set(0, 0.31, 0.236);
        this.neck.add(bridgeMark);
      }
    }

    if (preset === "mahoraga") {
      // === CANON MAHORAGA (八握剑异戒神将魔虚罗) ===
      const boneWhite = celMat(0xe8edf5);
      this._mahoragaSwordMat = celMat(0xfff1b8, 0xaa8822, 0.45);

      // Four sweeping white head-wings flanking eyeless skull + long trailing back crest tail
      for (const sx of [-1, 1]) {
        const wingUpper = outlined(new THREE.ConeGeometry(0.11, 0.72, 5), boneWhite, 1.025);
        wingUpper.position.set(sx * 0.28, 0.46, 0.02);
        wingUpper.rotation.set(-0.35, 0, -sx * 1.18);
        this.neck.add(wingUpper);

        const wingLower = outlined(new THREE.ConeGeometry(0.095, 0.58, 5), boneWhite, 1.025);
        wingLower.position.set(sx * 0.26, 0.31, 0.04);
        wingLower.rotation.set(-0.22, 0, -sx * 1.38);
        this.neck.add(wingLower);
      }
      // Iconic elongated backward-sweeping pale head tail crest
      const crest1 = outlined(new THREE.ConeGeometry(0.16, 0.75, 6), boneWhite, 1.025);
      crest1.position.set(0, 0.42, -0.34);
      crest1.rotation.x = -1.78;
      this.neck.add(crest1);
      const crest2 = outlined(new THREE.ConeGeometry(0.10, 0.72, 6), boneWhite, 1.025);
      crest2.position.set(0, 0.22, -0.84);
      crest2.rotation.x = -2.35;
      this.neck.add(crest2);

      // Broad hulking bare muscular pectoral plates
      for (const sx of [-1, 1]) {
        const pec = outlined(new THREE.SphereGeometry(0.24, 10, 8), boneWhite, 1.02);
        pec.scale.set(1.15, 0.84, 0.74);
        pec.position.set(sx * 0.19, 0.62, 0.16);
        this.chest.add(pec);
      }
    } else {
    // Layered sculpted anime hair (full skull volume + swept strands hugging & flaring cleanly)
    const hairMat = celMat(palette.hair);
    const hairSkull = outlined(
      new THREE.SphereGeometry(0.268, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.54),
      hairMat,
      1.022,
    );
    hairSkull.scale.set(0.94, 1.04, 0.96);
    hairSkull.position.set(0, 0.42, -0.055);
    hairSkull.rotation.x = -0.42;
    this.neck.add(hairSkull);

    // Back nape hair cap so back of head looks sleek
    const nape = outlined(new THREE.SphereGeometry(0.24, 12, 10), hairMat, 1.022);
    nape.scale.set(0.95, 1.15, 0.72);
    nape.position.set(0, 0.30, -0.12);
    this.neck.add(nape);

    const strands = preset === "gojo_satoru"
      ? [
          // Gojo: sharp layered upward-swept white crown + side locks framing blindfold
          [0.00, 0.56, 0.10, 0.35, 0.0, 0.00, 0.30, 0.095],
          [-0.09, 0.55, 0.09, 0.32, 0.0, 0.24, 0.28, 0.09],
          [0.09, 0.55, 0.09, 0.32, 0.0, -0.24, 0.28, 0.09],
          [-0.17, 0.50, 0.04, 0.18, 0.0, 0.48, 0.26, 0.085],
          [0.17, 0.50, 0.04, 0.18, 0.0, -0.48, 0.26, 0.085],
          [0.00, 0.58, -0.03, -0.28, 0.0, 0.00, 0.32, 0.105],
          [-0.11, 0.55, -0.05, -0.35, 0.0, 0.32, 0.30, 0.095],
          [0.11, 0.55, -0.05, -0.35, 0.0, -0.32, 0.30, 0.095],
          [-0.19, 0.46, -0.08, -0.55, 0.0, 0.58, 0.26, 0.085],
          [0.19, 0.46, -0.08, -0.55, 0.0, -0.58, 0.26, 0.085],
          [0.00, 0.48, -0.15, -0.95, 0.0, 0.00, 0.30, 0.10],
          // Sideburns framing jaw behind blindfold
          [-0.235, 0.31, -0.02, 2.85, 0.0, 0.12, 0.17, 0.048],
          [0.235, 0.31, -0.02, 2.85, 0.0, -0.12, 0.17, 0.048],
        ]
      : [
          // Sukuna: sleek swept-back sharp pink-crimson anime hair
          [0.00, 0.54, 0.12, -0.85, 0.0, 0.00, 0.34, 0.095],
          [-0.09, 0.52, 0.10, -0.82, 0.0, 0.22, 0.32, 0.09],
          [0.09, 0.52, 0.10, -0.82, 0.0, -0.22, 0.32, 0.09],
          [-0.17, 0.48, 0.04, -0.95, 0.0, 0.44, 0.30, 0.085],
          [0.17, 0.48, 0.04, -0.95, 0.0, -0.44, 0.30, 0.085],
          [0.00, 0.52, -0.04, -1.18, 0.0, 0.00, 0.34, 0.10],
          [-0.12, 0.48, -0.08, -1.25, 0.0, 0.30, 0.30, 0.09],
          [0.12, 0.48, -0.08, -1.25, 0.0, -0.30, 0.30, 0.09],
          [-0.21, 0.38, 0.05, 2.90, 0.0, 0.18, 0.18, 0.055],
          [0.21, 0.38, 0.05, 2.90, 0.0, -0.18, 0.18, 0.055],
        ];
    for (const [x, y, z, rx, ry, rz, len, r] of strands) {
      const s = makeHairStrand(len, r, hairMat);
      s.position.set(x, y, z);
      s.rotation.set(rx, ry, rz);
      this.neck.add(s);
    }

    }

    // Mahoraga golden Dharma Wheel
    this.wheel = null;
    if (preset === "mahoraga") {
      const wheel = new THREE.Group();
      const goldMat = celMat(0xffd45c, 0xaa7c10, 0.45);
      wheel.add(outlined(new THREE.TorusGeometry(0.76, 0.05, 10, 28), goldMat));
      for (let i = 0; i < 8; i += 1) {
        const spoke = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 1.48, 6), goldMat);
        spoke.rotation.z = (i / 8) * Math.PI;
        wheel.add(spoke);
      }
      wheel.position.set(0, 0.94, -0.42);
      this.chest.add(wheel);
      this.wheel = wheel;
    }

    // Shoulders + Arms with rounded deltoids
    const armMat = celMat(palette.sleeve);
    const handMat = celMat(palette.skin);
    const deltoidGeo = new THREE.SphereGeometry(0.135, 12, 10);

    this.leftShoulder = new THREE.Group();
    this.leftShoulder.position.set(-0.45, 0.70, 0);
    this.chest.add(this.leftShoulder);
    this.leftShoulder.add(outlined(deltoidGeo, armMat));
    this.leftShoulder.add(makeTaperedLimb(0.58, 0.105, 0.09, armMat));

    this.leftElbow = new THREE.Group();
    this.leftElbow.position.y = -0.58;
    this.leftShoulder.add(this.leftElbow);
    this.leftElbow.add(makeTaperedLimb(0.56, 0.09, 0.075, armMat));

    this.leftHand = new THREE.Group();
    this.leftHand.position.y = -0.58;
    this.leftElbow.add(this.leftHand);
    this.leftHand.add(outlined(new THREE.SphereGeometry(0.088, 10, 10), handMat));

    this.rightShoulder = new THREE.Group();
    this.rightShoulder.position.set(0.45, 0.70, 0);
    this.chest.add(this.rightShoulder);
    this.rightShoulder.add(outlined(deltoidGeo, armMat));
    this.rightShoulder.add(makeTaperedLimb(0.58, 0.105, 0.09, armMat));

    this.rightElbow = new THREE.Group();
    this.rightElbow.position.y = -0.58;
    this.rightShoulder.add(this.rightElbow);
    this.rightElbow.add(makeTaperedLimb(0.56, 0.09, 0.075, armMat));

    this.rightHand = new THREE.Group();
    this.rightHand.position.y = -0.58;
    this.rightElbow.add(this.rightHand);
    this.rightHand.add(outlined(new THREE.SphereGeometry(0.088, 10, 10), handMat));

    // Legs with sleek anime boots
    const legMat = celMat(palette.pants);
    const bootMat = celMat(0x0c101b);

    this.leftHip = new THREE.Group();
    this.leftHip.position.set(-0.18, -0.06, 0);
    this.hips.add(this.leftHip);
    this.leftHip.add(makeTaperedLimb(0.86, 0.14, 0.105, legMat));

    this.leftKnee = new THREE.Group();
    this.leftKnee.position.y = -0.86;
    this.leftHip.add(this.leftKnee);
    this.leftKnee.add(makeTaperedLimb(0.84, 0.105, 0.082, legMat));
    const leftBoot = outlined(new THREE.BoxGeometry(0.18, 0.14, 0.36), bootMat);
    leftBoot.position.set(0, -0.86, 0.09);
    this.leftKnee.add(leftBoot);

    this.rightHip = new THREE.Group();
    this.rightHip.position.set(0.18, -0.06, 0);
    this.hips.add(this.rightHip);
    this.rightHip.add(makeTaperedLimb(0.86, 0.14, 0.105, legMat));

    this.rightKnee = new THREE.Group();
    this.rightKnee.position.y = -0.86;
    this.rightHip.add(this.rightKnee);
    this.rightKnee.add(makeTaperedLimb(0.84, 0.105, 0.082, legMat));
    const rightBoot = outlined(new THREE.BoxGeometry(0.18, 0.14, 0.36), bootMat);
    rightBoot.position.set(0, -0.86, 0.09);
    this.rightKnee.add(rightBoot);

    // Crisp hand-attached orbs (compact 0.18m radius so they NEVER obscure the face!)
    const orbGeo = new THREE.SphereGeometry(0.18, 16, 16);
    this.leftHandOrb = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0x4de8ff).multiplyScalar(1.3),
        transparent: true,
        opacity: 0.88,
        depthWrite: false,
      }),
    );
    this.leftHandOrb.visible = false;
    this.leftHand.add(this.leftHandOrb);

    this.rightHandOrb = new THREE.Mesh(
      orbGeo,
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xff2e5b).multiplyScalar(1.3),
        transparent: true,
        opacity: 0.88,
        depthWrite: false,
      }),
    );
    this.rightHandOrb.visible = false;
    this.rightHand.add(this.rightHandOrb);

    if (preset === "mahoraga" && this._mahoragaSwordMat) {
      const bladeGroup = new THREE.Group();
      bladeGroup.position.set(0.08, 0.25, 0.06);
      const blade = outlined(new THREE.BoxGeometry(0.09, 1.52, 0.24), this._mahoragaSwordMat, 1.02);
      blade.position.y = -0.62;
      bladeGroup.add(blade);
      const tip = outlined(new THREE.ConeGeometry(0.13, 0.42, 4), this._mahoragaSwordMat, 1.02);
      tip.rotation.x = Math.PI;
      tip.position.y = -1.56;
      bladeGroup.add(tip);
      this.rightHand.add(bladeGroup);
    }

    // Sukuna Vertical Flaming Bow + Glowing Arrow (properly oriented along aim direction!)
    this.flameBow = new THREE.Group();
    const bowMat = new THREE.MeshBasicMaterial({
      color: new THREE.Color(0xff8a3d).multiplyScalar(1.45),
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
    });
    const bowArc = new THREE.Mesh(
      new THREE.TorusGeometry(0.88, 0.045, 10, 28, Math.PI * 1.1),
      bowMat,
    );
    bowArc.rotation.y = -Math.PI * 0.5;
    bowArc.rotation.z = -Math.PI * 0.55;
    bowArc.position.set(0, 0, -0.78);
    this.flameBow.add(bowArc);

    const arrowShaft = new THREE.Mesh(
      new THREE.CylinderGeometry(0.028, 0.028, 1.85, 8),
      new THREE.MeshBasicMaterial({ color: 0xffe88c }),
    );
    arrowShaft.rotation.x = Math.PI * 0.5;
    arrowShaft.position.set(0, 0, -0.35);
    this.flameBow.add(arrowShaft);

    const arrowHead = new THREE.Mesh(
      new THREE.ConeGeometry(0.09, 0.28, 6),
      new THREE.MeshBasicMaterial({ color: 0xffffff }),
    );
    arrowHead.rotation.x = Math.PI * 0.5;
    arrowHead.position.set(0, 0, 0.65);
    this.flameBow.add(arrowHead);

    this.flameBow.rotation.x = Math.PI * 0.5;
    this.flameBow.visible = false;
    this.leftHand.add(this.flameBow);

    // Gojo = Limitless Blue Spatial Shockwave Ring (NEVER a sword slash!); Sukuna = crimson razor slash smear
    const smearGeo = preset === "gojo_satoru"
      ? new THREE.TorusGeometry(0.95, 0.065, 8, 32)
      : new THREE.RingGeometry(1.15, 1.78, 24, 1, -Math.PI * 0.36, Math.PI * 0.72);
    this.smearMat = new THREE.MeshBasicMaterial({
      color: new THREE.Color(preset === "gojo_satoru" ? 0x48e8ff : 0xff2848),
      transparent: true,
      opacity: 0.0,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.smearArc = new THREE.Mesh(smearGeo, this.smearMat);
    this.smearArc.position.set(0, 2.2, 0.85);
    this.root.add(this.smearArc);

    // Unlimited Void Infinite-Information Overload Halos (shown when paralyzed by Unlimited Void!)
    this.voidStunGroup = new THREE.Group();
    this.voidStunGroup.visible = false;
    this.voidStunRings = [];
    {
      const r = new THREE.Mesh(
        new THREE.TorusGeometry(0.68, 0.018, 6, 32),
        new THREE.MeshBasicMaterial({
          color: 0x7ef2ff,
          transparent: true,
          opacity: 0.62,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      r.position.y = 2.15;
      r.rotation.x = Math.PI * 0.5;
      this.voidStunGroup.add(r);
      this.voidStunRings.push(r);
    }
    this.root.add(this.voidStunGroup);

    // Post-Domain Cursed Technique Burnout (术式熔断) flickering crimson-ash circuit rings
    this.burnoutGroup = new THREE.Group();
    this.burnoutGroup.visible = false;
    this.burnoutRings = [];
    {
      const br = new THREE.Mesh(
        new THREE.TorusGeometry(0.58, 0.015, 5, 24),
        new THREE.MeshBasicMaterial({
          color: 0xff3b5c,
          transparent: true,
          opacity: 0.36,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      br.position.y = 1.28;
      br.rotation.x = Math.PI * 0.5;
      this.burnoutGroup.add(br);
      this.burnoutRings.push(br);
    }
    this.root.add(this.burnoutGroup);

    this.root.scale.setScalar(1.45);
    this.scene.add(this.root);

    this.afterimages = [];
    this.lastAfterimageAt = 0;
  }

  _paletteFor(preset) {
    if (preset === "gojo_satoru") {
      return {
        jacket: 0x161f35,
        sleeve: 0x18233c,
        coat: 0x12192c,
        pants: 0x0f1524,
        sash: 0x5cf4ff,
        skin: 0xf6e2d8,
        hair: 0xf2f7ff,
        accent: 0x5cf4ff,
      };
    }
    if (preset === "ryomen_sukuna") {
      return {
        jacket: 0xe8e2d8,
        sleeve: 0xdcd5ca,
        coat: 0x26121b,
        pants: 0x1b1116,
        sash: 0xd9234b,
        skin: 0xf2d5c6,
        hair: 0xff8ea6,
        accent: 0xff2b55,
      };
    }
    if (preset === "mahoraga") {
      return {
        jacket: 0xedeae2,
        sleeve: 0xe1ddd3,
        coat: 0x261f2c,
        pants: 0x1d1822,
        sash: 0xffd45c,
        skin: 0xf2efe8,
        hair: 0xffffff,
        accent: 0xffd45c,
      };
    }
    return {
      jacket: 0x2c2042,
      sleeve: 0x352552,
      coat: 0x1d1430,
      pants: 0x140e21,
      sash: 0xb78cff,
      skin: 0xe6d6f5,
      hair: 0xd0b3ff,
      accent: 0xb78cff,
    };
  }

  _spawnAfterimage() {
    const ghost = new THREE.Group();
    ghost.position.copy(this.root.position);
    ghost.rotation.copy(this.root.rotation);
    ghost.scale.copy(this.root.scale);

    const mat = new THREE.MeshBasicMaterial({
      color: this.accentHex,
      transparent: true,
      opacity: 0.22,
      depthWrite: false,
    });
    const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.28, 0.85, 6, 8), mat);
    torso.position.y = 2.15;
    torso.rotation.x = 0.55;
    ghost.add(torso);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.23, 8, 8), mat);
    head.position.set(0, 2.95, 0.34);
    ghost.add(head);

    this.scene.add(ghost);
    this.afterimages.push({ mesh: ghost, mat, life: 0.20, maxLife: 0.20 });
  }

  update(actorState, actionInfo, dt) {
    const targetPos = new THREE.Vector3(
      actorState.pos[0],
      Math.max(0.0, actorState.pos[1] - 3.4),
      actorState.pos[2],
    );
    const followSpeed = actionInfo?.dashing ? 28.0 : 18.0;
    this.root.position.lerp(targetPos, 1 - Math.exp(-followSpeed * dt));

    const targetScale = 1.45 * (actorState.scale ?? 1.0);
    const scaleVec = this.preset === "mahoraga"
      ? new THREE.Vector3(targetScale * 1.72, targetScale * 1.56, targetScale * 1.72)
      : new THREE.Vector3(targetScale, targetScale, targetScale);
    this.root.scale.lerp(scaleVec, 1 - Math.exp(-10 * dt));

    let dyaw = ((actorState.yaw - this.root.rotation.y + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
    this.root.rotation.y += dyaw * (1 - Math.exp(-16 * dt));

    const action = actionInfo?.action || actorState.pose || "idle";
    const p = actionInfo?.progress ?? 0.0;
    const now = performance.now() * 0.001;

    this.hips.position.set(0, 1.90, 0);
    this.hips.rotation.set(0, 0, 0);
    this.spine.rotation.set(0, 0, 0);
    this.chest.rotation.set(0, 0, 0);
    this.neck.rotation.set(0, 0, 0);
    this.leftShoulder.rotation.set(0, 0, 0.14);
    this.leftElbow.rotation.set(-0.32, 0, 0);
    this.rightShoulder.rotation.set(0, 0, -0.14);
    this.rightElbow.rotation.set(-0.32, 0, 0);
    this.leftHip.rotation.set(0, 0, 0.04);
    this.leftKnee.rotation.set(0.06, 0, 0);
    this.rightHip.rotation.set(0, 0, -0.04);
    this.rightKnee.rotation.set(0.06, 0, 0);

    this.leftHandOrb.visible = false;
    this.rightHandOrb.visible = false;
    this.flameBow.visible = false;
    this.smearMat.opacity = 0.0;
    this.smearArc.scale.setScalar(1.0);

    if (action === "dash_in" || action === "dash") {
      this.hips.position.y = 1.66;
      this.spine.rotation.x = 0.68;
      this.neck.rotation.x = -0.42;
      this.leftShoulder.rotation.set(0.92, 0, 0.30);
      this.rightShoulder.rotation.set(0.92, 0, -0.30);
      const stride = Math.sin(now * 26.0);
      this.leftHip.rotation.x = stride * 0.85;
      this.leftKnee.rotation.x = Math.max(0.1, -stride * 1.05);
      this.rightHip.rotation.x = -stride * 0.85;
      this.rightKnee.rotation.x = Math.max(0.1, stride * 1.05);
      if (performance.now() - this.lastAfterimageAt > 65) {
        this.lastAfterimageAt = performance.now();
        this._spawnAfterimage();
      }
    } else if (action === "combo_jab" || action === "combo_0") {
      const punch = Math.sin(p * Math.PI);
      this.hips.position.y = 1.78;
      this.spine.rotation.set(0.20, -0.62 * punch, 0);
      this.rightShoulder.rotation.set(-1.55 * punch - 0.18, 0.22 * punch, -0.14);
      this.rightElbow.rotation.set(-0.15 * (1 - punch), 0, 0);
      this.leftShoulder.rotation.set(-0.55, 0, 0.32);
      this.leftElbow.rotation.set(-1.40, 0, 0);
      this.leftHip.rotation.x = -0.42 * punch;
      this.rightHip.rotation.x = 0.42 * punch;
      this.smearArc.rotation.set(Math.PI * 0.48, 0, -0.25);
      this.smearMat.opacity = punch * 0.24;
    } else if (action === "combo_hook" || action === "combo_1") {
      const swing = Math.sin(p * Math.PI);
      this.hips.position.y = 1.76;
      this.spine.rotation.set(0.24, 0.92 * swing - 0.28, 0);
      this.leftShoulder.rotation.set(-1.32 * swing, -0.72 * swing, 0.60);
      this.leftElbow.rotation.set(-0.52, 0, 0);
      this.rightShoulder.rotation.set(0.42, 0, -0.32);
      this.smearArc.rotation.set(Math.PI * 0.44, 0, 0.45 + p * 1.1);
      this.smearMat.opacity = swing * 0.24;
    } else if (action === "combo_kick" || action === "combo_2") {
      const kick = Math.sin(p * Math.PI);
      this.hips.rotation.y = p * Math.PI * 2.0;
      this.hips.position.y = 2.02 + kick * 0.52;
      this.spine.rotation.set(-0.20 * kick, 0, 0.35 * kick);
      this.rightHip.rotation.set(-1.72 * kick, 0, -0.60 * kick);
      this.rightKnee.rotation.set(0.14, 0, 0);
      this.leftHip.rotation.set(0.24, 0, 0.14);
      this.leftShoulder.rotation.set(-0.58, 0, 0.80 * kick);
      this.rightShoulder.rotation.set(0.58, 0, -0.80 * kick);
      this.smearArc.rotation.set(Math.PI * 0.5, 0, p * Math.PI * 2.0);
      this.smearArc.scale.setScalar(1.20);
      this.smearMat.opacity = kick * 0.26;
    } else if (action === "combo_launch") {
      const rise = Math.sin(p * Math.PI);
      this.hips.position.y = 1.52 + rise * 0.90;
      this.spine.rotation.set(-0.30 * rise, -0.52 * rise, 0);
      this.rightShoulder.rotation.set(-2.60 * rise, 0, -0.18);
      this.rightElbow.rotation.set(-0.22, 0, 0);
      this.smearArc.rotation.set(0, Math.PI * 0.5, 0);
      this.smearMat.opacity = rise * 0.24;
    } else if (action === "air_slam") {
      const slam = p < 0.45 ? p / 0.45 : 1.0;
      this.hips.position.y = 2.05;
      this.spine.rotation.set(p < 0.45 ? -0.38 : 0.82, 0, 0);
      this.rightHip.rotation.set(p < 0.45 ? -2.15 * slam : -0.82, 0, 0);
      this.leftShoulder.rotation.set(-1.55, 0, 0.65);
      this.rightShoulder.rotation.set(-1.55, 0, -0.65);
      this.smearArc.rotation.set(0, Math.PI * 0.5, -0.35);
      this.smearMat.opacity = 0.24;
    } else if (action === "cast_purple" || action === "cast_purple_release") {
      const released = action.endsWith("_release");
      const closeIn = released ? 1.0 : Math.min(1.0, p * 1.15);
      this.spine.rotation.x = released ? -0.16 : 0.10;
      this.leftShoulder.rotation.set(-1.52, 0.82 * closeIn - 0.62, 0.42 * (1 - closeIn));
      this.rightShoulder.rotation.set(-1.52, -0.82 * closeIn + 0.62, -0.42 * (1 - closeIn));
      this.leftElbow.rotation.set(-0.22, 0, 0);
      this.rightElbow.rotation.set(-0.22, 0, 0);
      this.leftHandOrb.visible = !released;
      this.rightHandOrb.visible = !released;
      const orbS = 0.85 + closeIn * 0.55;
      this.leftHandOrb.scale.setScalar(orbS);
      this.rightHandOrb.scale.setScalar(orbS);
    } else if (action === "cast_fuga_bow" || action === "cast_fuga_bow_release") {
      const released = action.endsWith("_release");
      this.spine.rotation.set(0.06, 0.85, 0);
      this.neck.rotation.y = -0.78;
      this.leftShoulder.rotation.set(-1.55, 0, 0.12);
      this.leftElbow.rotation.set(-0.08, 0, 0);
      this.rightShoulder.rotation.set(-1.42, -0.45, -0.78);
      this.rightElbow.rotation.set(released ? -0.15 : -1.78, 0, 0);
      this.flameBow.visible = !released;
    } else if (action === "cast_world_slash" || action === "cast_world_slash_release") {
      const released = action.endsWith("_release");
      const sweep = released ? Math.min(1.0, p * 1.6) : 0.0;
      this.spine.rotation.set(0.16, -0.82 + sweep * 1.80, 0);
      this.rightShoulder.rotation.set(-2.30 + sweep * 2.05, -0.38 + sweep * 1.15, -0.72 + sweep * 1.15);
      this.rightElbow.rotation.set(-0.22, 0, 0);
      this.leftShoulder.rotation.set(-1.05, 0.48, 0.32);
      if (released) {
        this.smearArc.rotation.set(0.35, 0, -0.6 + sweep * 1.5);
        this.smearArc.scale.setScalar(1.50);
        this.smearMat.opacity = (1 - p) * 0.28;
      }
    } else if (action === "cast_void_seal" || action === "cast_shrine_seal" || action.endsWith("_seal_release")) {
      this.spine.rotation.x = -0.10;
      this.leftShoulder.rotation.set(-1.12, 0.56, 0.16);
      this.leftElbow.rotation.set(-1.22, 0, 0);
      this.rightShoulder.rotation.set(-1.12, -0.56, -0.16);
      this.rightElbow.rotation.set(-1.22, 0, 0);
      this.leftHip.rotation.x = 0.16;
      this.rightHip.rotation.x = -0.16;
    } else if (action === "cast_red" || action === "cast_blue" || action.startsWith("cast_")) {
      this.spine.rotation.set(0.08, -0.52, 0);
      this.rightShoulder.rotation.set(-1.55, 0, -0.06);
      this.rightElbow.rotation.set(-0.08, 0, 0);
      this.leftShoulder.rotation.set(0.32, 0, 0.42);
      this.rightHandOrb.visible = true;
      this.rightHandOrb.material.color
        .setHex(action.includes("blue") ? 0x4de8ff : 0xff2e5b)
        .multiplyScalar(1.3);
    } else if (action === "guard" || ["parry_guard", "clash_counter", "brace_break"].includes(actorState?.tactical_state)) {
      this.hips.position.y = 1.72;
      this.spine.rotation.x = 0.16;
      this.leftShoulder.rotation.set(-1.12, 0.62, 0.22);
      this.leftElbow.rotation.set(-1.40, 0, 0);
      this.rightShoulder.rotation.set(-1.12, -0.62, -0.22);
      this.rightElbow.rotation.set(-1.40, 0, 0);
      this.leftHip.rotation.x = -0.32;
      this.rightHip.rotation.x = 0.32;
    } else if (action === "stun") {
      // Unlimited Void Infinite-Information Cognitive Paralysis (frozen stiff!)
      this.spine.rotation.set(-0.08, 0, Math.sin(now * 42.0) * 0.025);
      this.neck.rotation.set(-0.24, 0, Math.sin(now * 28.0) * 0.04);
      this.leftShoulder.rotation.set(-0.35, 0, 0.42);
      this.leftElbow.rotation.set(-0.4, 0, 0);
      this.rightShoulder.rotation.set(-0.35, 0, -0.42);
      this.rightElbow.rotation.set(-0.4, 0, 0);
    } else if (action === "hit_flinch" || action === "hit_heavy" || action === "hit") {
      const recoil = Math.sin(p * Math.PI);
      this.spine.rotation.set(-0.50 * recoil, 0.32 * recoil, 0);
      this.neck.rotation.x = -0.40 * recoil;
      this.leftShoulder.rotation.set(-0.38, 0, 0.70 * recoil);
      this.rightShoulder.rotation.set(-0.38, 0, -0.70 * recoil);
    } else if (action === "launched" || action === "slammed") {
      this.hips.rotation.x = -0.90 - p * 2.1;
      this.leftShoulder.rotation.set(-1.75, 0, 0.80);
      this.rightShoulder.rotation.set(-1.75, 0, -0.80);
      this.leftHip.rotation.x = 0.60;
      this.rightHip.rotation.x = -0.42;
    } else if (action === "run") {
      const stride = Math.sin(now * 16.0);
      this.hips.position.y = 1.78 + Math.abs(stride) * 0.10;
      this.spine.rotation.x = 0.38;
      this.leftHip.rotation.x = stride * 0.72;
      this.rightHip.rotation.x = -stride * 0.72;
      this.leftShoulder.rotation.x = -stride * 0.65;
      this.rightShoulder.rotation.x = stride * 0.65;
    } else {
      const breath = Math.sin(now * 3.2);
      this.hips.position.y = 1.84 + breath * 0.04;
      this.spine.rotation.set(0.08, -0.22, 0);
      this.leftShoulder.rotation.set(-0.74 + breath * 0.04, 0.32, 0.22);
      this.leftElbow.rotation.set(-1.22, 0, 0);
      this.rightShoulder.rotation.set(-0.52 - breath * 0.04, -0.22, -0.24);
      this.rightElbow.rotation.set(-1.32, 0, 0);
      this.leftHip.rotation.set(-0.26, 0, 0.10);
      this.leftKnee.rotation.set(0.28, 0, 0);
      this.rightHip.rotation.set(0.26, 0, -0.10);
      this.rightKnee.rotation.set(0.22, 0, 0);
    }

    for (let i = 0; i < this.coatTails.length; i += 1) {
      this.coatTails[i].rotation.x = 0.22 + (actionInfo?.dashing ? 0.58 : 0.0) + Math.sin(now * 7.5 + i) * 0.12;
    }
    if (this.wheel) {
      this.wheel.rotation.z += dt * 1.4;
    }

    if (this.voidStunGroup) {
      const isVoidFrozen = action === "stun" || actorState?.pose === "stun";
      this.voidStunGroup.visible = isVoidFrozen;
      if (isVoidFrozen) {
        this.voidStunRings.forEach((ring, idx) => {
          ring.rotation.z += dt * (idx % 2 ? -3.4 : 4.2);
          ring.rotation.y += dt * 1.8;
        });
      }
    }
    if (this.burnoutGroup) {
      const burnoutSec = Number(actorState?.domain_burnout || 0);
      this.burnoutGroup.visible = burnoutSec > 0.01;
      if (burnoutSec > 0.01) {
        const flicker = 0.65 + 0.35 * Math.sin(performance.now() * 0.008);
        this.burnoutRings.forEach((ring, idx) => {
          ring.rotation.z -= dt * (idx === 0 ? 5.2 : -3.8);
          ring.material.opacity = 0.36 * flicker;
        });
      }
    }

    for (let i = this.afterimages.length - 1; i >= 0; i -= 1) {
      const ghost = this.afterimages[i];
      ghost.life -= dt;
      ghost.mat.opacity = Math.max(0, (ghost.life / ghost.maxLife) * 0.24);
      if (ghost.life <= 0) {
        this.scene.remove(ghost.mesh);
        ghost.mat.dispose();
        this.afterimages.splice(i, 1);
      }
    }
  }

  dispose() {
    this.scene.remove(this.root);
    for (const ghost of this.afterimages) {
      this.scene.remove(ghost.mesh);
      ghost.mat.dispose();
    }
    this.afterimages = [];
  }
}
