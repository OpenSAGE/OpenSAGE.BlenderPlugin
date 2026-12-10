# <pep8 compliant>
# Written by Stephan Vedder and Michael Schnabel

from ...common.utils.helpers import *
from ...common.structs.collision_box import *


def retrieve_boxes(container_name):
    boxes = []

    for mesh_object in get_objects('MESH'):
        if mesh_object.data.object_type != 'BOX':
            continue
        name = container_name + '.' + mesh_object.name
        # the engine spans boxes from center - extend to center + extend
        corners = [mesh_object.matrix_basis @ vertex.co for vertex in mesh_object.data.vertices]
        lower = Vector([min(corner[i] for corner in corners) for i in range(3)])
        upper = Vector([max(corner[i] for corner in corners) for i in range(3)])
        box = CollisionBox(
            name_=name,
            center=(lower + upper) / 2)

        box.extend = (upper - lower) / 2

        box.box_type = int(mesh_object.data.box_type)

        if 'PHYSICAL' in mesh_object.data.box_collision_types:
            box.collision_types |= COLLISION_TYPE_PHYSICAL
        if 'PROJECTILE' in mesh_object.data.box_collision_types:
            box.collision_types |= COLLISION_TYPE_PROJECTILE
        if 'VIS' in mesh_object.data.box_collision_types:
            box.collision_types |= COLLISION_TYPE_VIS
        if 'CAMERA' in mesh_object.data.box_collision_types:
            box.collision_types |= COLLISION_TYPE_CAMERA
        if 'VEHICLE' in mesh_object.data.box_collision_types:
            box.collision_types |= COLLISION_TYPE_VEHICLE

        for material in mesh_object.data.materials:
            box.color = RGBA(material.diffuse_color)
        boxes.append(box)
    return boxes
