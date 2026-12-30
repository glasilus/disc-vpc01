#include "camera_source.h"
#import <AVFoundation/AVFoundation.h>

std::vector<CameraInfo> enumerate_cameras() {
    std::vector<CameraInfo> cameras;
    @autoreleasepool {
        NSArray<AVCaptureDevice*>* devices = [AVCaptureDevice devicesWithMediaType:AVMediaTypeVideo];
        for (AVCaptureDevice* device in devices) {
            const char* name = device.localizedName.UTF8String;
            cameras.push_back({(int)cameras.size(), name ? name : "Camera"});
        }
    }
    return cameras;
}
