"""R2: the visible shaft must agree with the group, even beside a broad flight."""
import cv2
import numpy as np

from localdarts_vision.calibration import CameraCalibration
from localdarts_vision.detection import observe_camera


def scene():
    rng = np.random.default_rng(162)
    before = rng.integers(100,201,(400,640,3),dtype=np.uint8)
    # 290 px Gesamtprojektion entsprechen 145 mm, innerhalb der physischen Grenze.
    return before, before.copy(), CameraCalibration('test',np.array([[2.,0,320],[0,2.,200],[0,0,1.]]),(640,400),'',None,'synthetic')


def test_nearly_parallel_neighbor_barrel_does_not_steal_the_flight():
    before,after,cal=scene()
    cv2.circle(after,(130,70),45,(30,32,28),-1)
    cv2.line(after,(130,100),(150,240),(30,32,28),9)
    cv2.line(after,(155,280),(158,315),(30,32,28),7)
    # Larger detached barrel of the adjacent, almost parallel dart. Its line
    # intersects the flight, but contradicts the already visible shaft.
    cv2.line(after,(205,230),(220,270),(30,32,28),9)
    result=observe_camera(before,after,cal)
    assert result.found
    assert np.linalg.norm(np.array(result.tip_px)-[158,315]) < 7
    assert result.merged_components == 2


def test_transverse_thin_flight_is_oriented_by_its_barrel():
    before,after,cal=scene()
    cv2.ellipse(after,(180,60),(35,12),0,0,360,(30,32,28),-1)
    cv2.line(after,(180,100),(180,190),(30,32,28),9)
    result=observe_camera(before,after,cal)
    assert result.found
    assert np.linalg.norm(np.array(result.tip_px)-[180,195]) < 7
    assert result.merged_components == 2


def test_flight_edge_behind_round_flight_is_not_a_board_side_body():
    before,after,_=scene()
    cv2.circle(after,(280,100),30,(30,32,28),-1)
    cv2.line(after,(100,100),(150,100),(30,32,28),7)
    # Only the wide flight end projects plausibly onto the board. The narrow
    # piece lies behind it, so it cannot justify that end as a dart tip.
    cal=CameraCalibration('test',np.array([[-1.5,0,510],[0,1.5,100],[0,0,1.]]),(640,400),'',None,'synthetic')
    result=observe_camera(before,after,cal)
    assert not result.found and result.reason == 'nicht_laenglich'
