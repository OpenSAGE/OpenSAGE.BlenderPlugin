# <pep8 compliant>
# Written by Stephan Vedder and Michael Schnabel

import bpy

from io_mesh_w3d.common.utils.box_import import *
from tests.common.helpers.collision_box import *
from tests.common.helpers.hlod import *
from tests.common.helpers.hierarchy import *
from tests.utils import *


class TestBoxImportUtils(TestCase):
    def test_import_box(self):
        box = get_collision_box()
        hlod = get_hlod()
        sub_object = get_hlod_sub_object(bone=1, name='containerName.box')
        hlod.lod_arrays[0].sub_objects = [sub_object]

        hierarchy = get_hierarchy()

        fake_rig = bpy.data.objects.new('rig', bpy.data.armatures.new('rig'))

        create_box(box, bpy.context.scene.collection)
        rig_box(box, hierarchy, fake_rig, sub_object)

        self.assertTrue('BOUNDINGBOX' in bpy.data.objects)

    def test_import_box_collision_types(self):
        box = get_collision_box()
        box.collision_types = COLLISION_TYPE_PHYSICAL | COLLISION_TYPE_PROJECTILE | COLLISION_TYPE_VIS | COLLISION_TYPE_CAMERA | COLLISION_TYPE_VEHICLE
        hlod = get_hlod()
        sub_object = get_hlod_sub_object(bone=1, name='containerName.box')
        hlod.lod_arrays[0].sub_objects = [sub_object]

        hierarchy = get_hierarchy()

        fake_rig = bpy.data.objects.new('rig', bpy.data.armatures.new('rig'))

        create_box(box, bpy.context.scene.collection)
        rig_box(box, hierarchy, fake_rig, sub_object)

        self.assertTrue('BOUNDINGBOX' in bpy.data.objects)

    def test_import_box_spans_extend_around_the_center(self):
        box = get_collision_box()
        box.center = Vector((1.0, 2.0, 5.0))
        box.extend = Vector((1.0, 2.0, 5.0))

        create_box(box, bpy.context.scene.collection)

        box_object = bpy.data.objects[box.name()]
        corners = [box_object.matrix_basis @ vertex.co for vertex in box_object.data.vertices]
        compare_vectors(self, Vector((0.0, 0.0, 0.0)), Vector([min(c[i] for c in corners) for i in range(3)]))
        compare_vectors(self, Vector((2.0, 4.0, 10.0)), Vector([max(c[i] for c in corners) for i in range(3)]))
