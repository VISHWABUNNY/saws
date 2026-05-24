"""
Lightweight GLB/glTF 3D model viewer for PyQt5.
Uses trimesh for loading and QOpenGLWidget + PyOpenGL for rendering.
Renders with auto-rotation and dark background matching the SAWS theme.
"""
import os
import math
import numpy as np
from PyQt5 import QtCore, QtWidgets

try:
    from PyQt5.QtWidgets import QOpenGLWidget
    from OpenGL import GL
    _GL_OK = True
except ImportError:
    _GL_OK = False

try:
    import trimesh
    _TRIMESH_OK = True
except ImportError:
    _TRIMESH_OK = False


class ModelViewer(QOpenGLWidget if _GL_OK else QtWidgets.QWidget):
    """
    Renders a .glb/.gltf 3D model with auto-rotation inside a QOpenGLWidget.
    Falls back to a placeholder label if OpenGL or trimesh is unavailable.
    """

    def __init__(self, glb_path: str = "", parent=None):
        super().__init__(parent)
        self._glb_path = glb_path
        self._vertices = None
        self._normals = None
        self._faces = None
        self._center = np.zeros(3)
        self._scale = 1.0
        self._angle = 0.0
        self._loaded = False

        self.setMinimumHeight(120)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                           QtWidgets.QSizePolicy.Expanding)

        if not _GL_OK or not _TRIMESH_OK:
            # Fallback: just show a dark placeholder
            self.setStyleSheet("background: #0b0f19; border: 1px solid rgba(255,32,32,0.15); border-radius: 8px;")
            lbl = QtWidgets.QLabel("3D Viewer (OpenGL unavailable)", self)
            lbl.setStyleSheet("color: rgba(255,32,32,0.4); font-size: 10px;")
            lbl.setAlignment(QtCore.Qt.AlignCenter)
            lay = QtWidgets.QVBoxLayout(self)
            lay.addWidget(lbl)
            return

        # Auto-rotation timer
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._rotate)
        self._timer.start(33)  # ~30 FPS

    def _load_mesh(self):
        """Load GLB file with trimesh and extract geometry."""
        if not _TRIMESH_OK or not os.path.exists(self._glb_path):
            return

        try:
            scene = trimesh.load(self._glb_path, force='scene')

            # Combine all meshes in the scene into one
            if isinstance(scene, trimesh.Scene):
                mesh = scene.dump(concatenate=True)
            elif isinstance(scene, trimesh.Trimesh):
                mesh = scene
            else:
                return

            self._vertices = np.array(mesh.vertices, dtype=np.float32)
            self._faces = np.array(mesh.faces, dtype=np.uint32)

            # Compute normals
            if mesh.vertex_normals is not None and len(mesh.vertex_normals) > 0:
                self._normals = np.array(mesh.vertex_normals, dtype=np.float32)
            else:
                self._normals = np.zeros_like(self._vertices)

            # Center and scale
            bbox_min = self._vertices.min(axis=0)
            bbox_max = self._vertices.max(axis=0)
            self._center = (bbox_min + bbox_max) / 2.0
            extent = (bbox_max - bbox_min).max()
            self._scale = 2.0 / extent if extent > 0 else 1.0
            self._loaded = True

        except Exception as e:
            print(f"[ModelViewer] Failed to load GLB: {e}")

    def initializeGL(self):
        GL.glClearColor(0.043, 0.059, 0.098, 1.0)  # #0b0f19
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_LIGHT0)
        GL.glEnable(GL.GL_COLOR_MATERIAL)
        GL.glEnable(GL.GL_NORMALIZE)
        GL.glShadeModel(GL.GL_SMOOTH)

        # Red-tinted light to match SAWS theme
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_POSITION, [1.0, 2.0, 3.0, 0.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_AMBIENT,  [0.15, 0.02, 0.02, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_DIFFUSE,  [0.9, 0.15, 0.1, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_SPECULAR, [1.0, 0.3, 0.2, 1.0])

        # Secondary fill light
        GL.glEnable(GL.GL_LIGHT1)
        GL.glLightfv(GL.GL_LIGHT1, GL.GL_POSITION, [-2.0, -1.0, 1.0, 0.0])
        GL.glLightfv(GL.GL_LIGHT1, GL.GL_DIFFUSE,  [0.2, 0.05, 0.05, 1.0])

        self._load_mesh()

    def resizeGL(self, w, h):
        GL.glViewport(0, 0, w, h)
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glLoadIdentity()
        aspect = w / h if h > 0 else 1.0
        # Perspective projection
        fov = 40.0
        near, far = 0.1, 100.0
        top = near * math.tan(math.radians(fov / 2))
        right = top * aspect
        GL.glFrustum(-right, right, -top, top, near, far)
        GL.glMatrixMode(GL.GL_MODELVIEW)

    def paintGL(self):
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        GL.glLoadIdentity()

        # Camera
        GL.glTranslatef(0.0, 0.0, -3.5)

        if not self._loaded:
            return

        # Auto-rotation
        GL.glRotatef(15, 1, 0, 0)                    # slight tilt
        GL.glRotatef(self._angle, 0, 1, 0)            # turntable

        # Center and scale the model
        GL.glScalef(self._scale, self._scale, self._scale)
        GL.glTranslatef(-self._center[0], -self._center[1], -self._center[2])

        # Material: dark metallic with red specular
        GL.glColor3f(0.35, 0.35, 0.38)  # base dark metallic gray
        GL.glMaterialfv(GL.GL_FRONT, GL.GL_SPECULAR, [1.0, 0.3, 0.2, 1.0])
        GL.glMaterialf(GL.GL_FRONT, GL.GL_SHININESS, 60.0)

        # Draw mesh
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_NORMAL_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, self._vertices)
        GL.glNormalPointer(GL.GL_FLOAT, 0, self._normals)
        GL.glDrawElements(GL.GL_TRIANGLES, self._faces.size,
                          GL.GL_UNSIGNED_INT, self._faces)
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        GL.glDisableClientState(GL.GL_NORMAL_ARRAY)

    def _rotate(self):
        self._angle = (self._angle + 0.6) % 360.0
        self.update()
