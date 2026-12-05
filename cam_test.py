import cv2

CAM = '/dev/v4l/by-id/usb-Sonix_Technology_Co.__Ltd._USB_2.0_Camera-video-index0'

cap = cv2.VideoCapture(CAM, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
print('열림:', cap.isOpened())

for _ in range(5):          # 처음 몇 장은 어두울 수 있어서 버림
    ok, frame = cap.read()
print('읽기:', ok, None if frame is None else frame.shape)

if ok:
    cv2.imwrite('cam_test.jpg', frame)
    print('cam_test.jpg 저장됨')
cap.release()