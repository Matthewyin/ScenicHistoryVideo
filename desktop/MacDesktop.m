#import <AppKit/AppKit.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#import <CoreVideo/CoreVideo.h>
#import <ApplicationServices/ApplicationServices.h>

@interface TSDisplay : NSObject <SCStreamOutput, SCStreamDelegate>
@property(nonatomic,strong) SCStream *stream;
@property(nonatomic) CVPixelBufferRef latest;
@property(nonatomic) BOOL stopped;
@property(nonatomic) BOOL failed;
@end

@implementation TSDisplay
- (void)stream:(SCStream *)stream didStopWithError:(NSError *)error {
    @synchronized(self) { if (!self.stopped) self.failed = YES; }
}
- (void)stream:(SCStream *)stream didOutputSampleBuffer:(CMSampleBufferRef)sample ofType:(SCStreamOutputType)type {
    CVPixelBufferRef pixels = CMSampleBufferGetImageBuffer(sample);
    if (!pixels || !CMSampleBufferIsValid(sample)) return;
    @synchronized(self) {
        if (self.stopped) return;
        CVPixelBufferRetain(pixels);
        if (_latest) CVPixelBufferRelease(_latest);
        _latest = pixels;
    }
}
- (void)dealloc { if (_latest) CVPixelBufferRelease(_latest); }
@end

int ts_permissions(int ask) {
    BOOL screen = CGPreflightScreenCaptureAccess();
    BOOL input = CGPreflightPostEventAccess();
    if (ask && !screen) screen = CGRequestScreenCaptureAccess();
    if (ask && screen && !input) input = CGRequestPostEventAccess();
    return (screen ? 1 : 0) | (input ? 2 : 0);
}

void *ts_start(int w, int h) {
    TSDisplay *capture = [TSDisplay new];
    CGDirectDisplayID target = CGMainDisplayID();
    [SCShareableContent getShareableContentExcludingDesktopWindows:NO onScreenWindowsOnly:YES
        completionHandler:^(SCShareableContent *content, NSError *error) {
        SCDisplay *selected = nil;
        for (SCDisplay *d in content.displays) if (d.displayID == target) selected = d;
        @synchronized(capture) {
            if (capture.stopped) return;
            if (!selected) { capture.failed = YES; return; }
            SCContentFilter *filter = [[SCContentFilter alloc] initWithDisplay:selected excludingWindows:@[]];
            SCStreamConfiguration *config = [SCStreamConfiguration new];
            config.width = w; config.height = h;
            config.pixelFormat = kCVPixelFormatType_32BGRA;
            config.showsCursor = NO;
            config.minimumFrameInterval = CMTimeMake(1, 30);
            config.queueDepth = 3;
            capture.stream = [[SCStream alloc] initWithFilter:filter configuration:config delegate:capture];
            NSError *problem = nil;
            dispatch_queue_t queue = dispatch_queue_create("townscroll.screen", DISPATCH_QUEUE_SERIAL);
            if (![capture.stream addStreamOutput:capture type:SCStreamOutputTypeScreen sampleHandlerQueue:queue error:&problem]) {
                capture.failed = YES; return;
            }
            [capture.stream startCaptureWithCompletionHandler:^(NSError *err) {
                if (err) { @synchronized(capture) { capture.failed = YES; } }
            }];
        }
    }];
    return (__bridge_retained void *)capture;
}

int ts_size(int axis) {
    CGDisplayModeRef mode = CGDisplayCopyDisplayMode(CGMainDisplayID());
    if (mode) {
        size_t pixels = axis ? CGDisplayModeGetPixelHeight(mode) : CGDisplayModeGetPixelWidth(mode);
        CGDisplayModeRelease(mode);
        if (pixels) return (int)pixels;
    }
    CGRect r = CGDisplayBounds(CGMainDisplayID());
    return axis ? (int)r.size.height : (int)r.size.width;
}

int ts_frame(void *handle, void *out, int width, int height, int stride) {
    TSDisplay *capture = (__bridge TSDisplay *)handle;
    @synchronized(capture) {
        if (capture.failed || capture.stopped) return -1;
        CVPixelBufferRef p = capture.latest;
        if (!p) return 0;
        if (CVPixelBufferGetWidth(p) != width || CVPixelBufferGetHeight(p) != height ||
            stride < width * 4 || CVPixelBufferGetPixelFormatType(p) != kCVPixelFormatType_32BGRA) return -1;
        if (CVPixelBufferLockBaseAddress(p, kCVPixelBufferLock_ReadOnly) != kCVReturnSuccess) return -1;
        const unsigned char *src = CVPixelBufferGetBaseAddress(p);
        size_t step = CVPixelBufferGetBytesPerRow(p);
        for (int y = 0; y < height; y++)
            memcpy((unsigned char *)out + y * stride, src + y * step, width * 4);
        CVPixelBufferUnlockBaseAddress(p, kCVPixelBufferLock_ReadOnly);
        return 1;
    }
}

void ts_stop(void *handle) {
    TSDisplay *capture = (__bridge_transfer TSDisplay *)handle;
    @synchronized(capture) {
        capture.stopped = YES;
        [capture.stream stopCaptureWithCompletionHandler:^(NSError *err) {}];
        capture.stream = nil;
    }
}

static void post(CGEventRef e, int mods) {
    if (!e) return;
    CGEventFlags flags = 0;
    if (mods & 1) flags |= kCGEventFlagMaskShift;
    if (mods & 2) flags |= kCGEventFlagMaskControl;
    if (mods & 4) flags |= kCGEventFlagMaskAlternate;
    if (mods & 8) flags |= kCGEventFlagMaskCommand;
    CGEventSetFlags(e, flags);
    CGEventPost(kCGHIDEventTap, e);
    CFRelease(e);
}

void ts_key(int code, int down, int mods) {
    if (code >= 0 && code <= 126) post(CGEventCreateKeyboardEvent(NULL, code, down), mods);
}

void ts_pointer(int action, int button, double x, double y, int mods, int count) {
    CGRect r = CGDisplayBounds(CGMainDisplayID());
    CGPoint point = CGPointMake(r.origin.x + x * (r.size.width - 1), r.origin.y + y * (r.size.height - 1));
    CGEventType types[][3] = {
        {kCGEventMouseMoved, kCGEventMouseMoved, kCGEventMouseMoved},
        {kCGEventLeftMouseDown,kCGEventRightMouseDown,kCGEventOtherMouseDown},
        {kCGEventLeftMouseUp,kCGEventRightMouseUp,kCGEventOtherMouseUp},
        {kCGEventLeftMouseDragged,kCGEventRightMouseDragged,kCGEventOtherMouseDragged}
    };
    if (action < 0 || action > 3 || button < 0 || button > 2) return;
    CGEventRef e = CGEventCreateMouseEvent(NULL, types[action][button], point, button);
    if (e && count > 0) CGEventSetIntegerValueField(e, kCGMouseEventClickState, count);
    post(e, mods);
}

void ts_scroll(int delta, int mods) {
    post(CGEventCreateScrollWheelEvent(NULL,kCGScrollEventUnitLine,1,delta), mods);
}
