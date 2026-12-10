#import <AppKit/AppKit.h>
#import <dispatch/dispatch.h>
#import <errno.h>
#import <fcntl.h>
#import <stdio.h>
#import <string.h>
#import <sys/file.h>
#import <sys/stat.h>
#import <unistd.h>

@interface MVInstaller : NSObject <NSApplicationDelegate>
@property(nonatomic, strong) NSURL *testRoot;
@property(nonatomic, strong) NSURL *logURL;
@property(nonatomic, strong) NSWindow *progress;
@property(nonatomic, strong) NSTask *task;
@end

@implementation MVInstaller

- (NSURL *)destination {
    NSURL *home = self.testRoot ?: NSFileManager.defaultManager.homeDirectoryForCurrentUser;
    return [home URLByAppendingPathComponent:@"Applications" isDirectory:YES];
}

- (NSModalResponse)ask:(NSString *)message details:(NSString *)details buttons:(NSArray<NSString *> *)titles {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = message;
    alert.informativeText = details;
    for (NSString *title in titles) [alert addButtonWithTitle:title];
    // In the isolated Finder test, click the default button on this same dialog.
    NSTimer *timer = nil;
    if (self.testRoot) {
        timer = [NSTimer timerWithTimeInterval:0.4 repeats:NO block:^(NSTimer *unused) {
            [alert.buttons.firstObject performClick:nil];
        }];
        [NSRunLoop.currentRunLoop addTimer:timer forMode:NSModalPanelRunLoopMode];
    }
    NSModalResponse response = [alert runModal];
    [timer invalidate];
    return response;
}

- (void)reportFailure:(NSString *)message {
    NSMutableArray *buttons = [NSMutableArray arrayWithObject:@"Zamknij"];
    if (self.logURL) [buttons addObject:@"Pokaż dziennik"];
    if ([self ask:@"Instalacja nie powiodła się" details:message buttons:buttons] == NSAlertSecondButtonReturn) {
        [NSWorkspace.sharedWorkspace activateFileViewerSelectingURLs:@[self.logURL]];
    }
    [NSApp terminate:nil];
}

- (void)showProgress {
    NSWindow *window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 440, 94)
        styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    window.title = @"Instalowanie Magister Verbatim";
    NSTextField *label = [NSTextField labelWithString:@"Pobieranie i przygotowywanie składników…"];
    label.frame = NSMakeRect(24, 50, 392, 22);
    [window.contentView addSubview:label];
    NSProgressIndicator *bar = [[NSProgressIndicator alloc] initWithFrame:NSMakeRect(24, 22, 392, 16)];
    bar.indeterminate = YES;
    [window.contentView addSubview:bar];
    [bar startAnimation:nil];
    [window center];
    [window makeKeyAndOrderFront:nil];
    self.progress = window;
}

- (void)finished:(int)status {
    self.task = nil;
    [self.progress orderOut:nil];
    if (status != 0) {
        NSString *log = [NSString stringWithContentsOfURL:self.logURL encoding:NSUTF8StringEncoding error:NULL];
        NSArray<NSString *> *lines = [[log stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet]
                                      componentsSeparatedByString:@"\n"];
        NSString *last = lines.lastObject;
        NSString *message = [last containsString:@"Kod zakończenia:"] ? last :
            [NSString stringWithFormat:@"Instalacja zakończyła się z kodem %d.", status];
        for (NSString *line in lines.reverseObjectEnumerator) {
            if ([line hasPrefix:@"Błąd instalacji: "]) {
                message = [NSString stringWithFormat:@"%@\n%@", line, message];
                break;
            }
        }
        if (status == 137) message = [message stringByAppendingString:@"\nProces został przerwany."];
        [self reportFailure:message];
        return;
    }
    if ([self ask:@"Magister Verbatim jest gotowy do uruchomienia." details:@"" buttons:@[@"Uruchom", @"Zamknij"]]
            != NSAlertFirstButtonReturn) {
        [NSApp terminate:nil];
        return;
    }
    NSURL *app = [self.destination URLByAppendingPathComponent:@"MagisterVerbatim.app"];
    NSWorkspaceOpenConfiguration *config = [NSWorkspaceOpenConfiguration configuration];
    if (self.testRoot) {
        config.createsNewApplicationInstance = YES;
        config.arguments = @[@"--screenshot", [self.testRoot URLByAppendingPathComponent:@"main.png"].path];
        config.environment = @{@"MAGISTER_VERBATIM_HOME": [self.testRoot URLByAppendingPathComponent:@"data"].path};
    }
    [NSWorkspace.sharedWorkspace openApplicationAtURL:app configuration:config
        completionHandler:^(NSRunningApplication *running, NSError *error) {
            dispatch_async(dispatch_get_main_queue(), ^{
                if (error) {
                    [self ask:@"Nie udało się otworzyć zainstalowanej aplikacji."
                         details:error.localizedDescription buttons:@[@"Zamknij"]];
                }
                [NSApp terminate:nil];
            });
        }];
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    [NSApp activateIgnoringOtherApps:YES];
    NSString *prompt = @"Instalator pobierze Pythona i biblioteki, a następnie zapisze program w Twoim folderze Aplikacje. Przed aktualizacją zamknij Magister Verbatim. Modele wybierzesz po uruchomieniu programu.";
    if ([self ask:@"Zainstalować Magister Verbatim?" details:prompt buttons:@[@"Zainstaluj", @"Anuluj"]]
            != NSAlertFirstButtonReturn) {
        [NSApp terminate:nil];
        return;
    }

    NSFileManager *fm = NSFileManager.defaultManager;
    NSURL *logs = self.testRoot ?: [fm.homeDirectoryForCurrentUser URLByAppendingPathComponent:@"Library/Logs/MagisterVerbatim"];
    NSError *error = nil;
    if (![fm createDirectoryAtURL:logs withIntermediateDirectories:YES
                       attributes:@{NSFilePosixPermissions:@0700} error:&error]) {
        [self reportFailure:error.localizedDescription];
        return;
    }
    NSURL *log = [logs URLByAppendingPathComponent:[@"install." stringByAppendingString:NSUUID.UUID.UUIDString]];
    int fd = open(log.fileSystemRepresentation, O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) {
        [self reportFailure:@"Nie można utworzyć dziennika instalacji."];
        return;
    }
    self.logURL = log;
    NSFileHandle *handle = [[NSFileHandle alloc] initWithFileDescriptor:fd closeOnDealloc:YES];
    NSURL *script = [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"install.sh"];
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:@"/bin/sh"];
    task.arguments = self.testRoot ? @[script.path, @"--test", self.destination.path] : @[script.path];
    task.standardInput = NSFileHandle.fileHandleWithNullDevice;
    task.standardOutput = handle;
    task.standardError = handle;
    task.terminationHandler = ^(NSTask *done) {
        int status = done.terminationStatus;
        if (done.terminationReason == NSTaskTerminationReasonUncaughtSignal) status += 128;
        dispatch_async(dispatch_get_main_queue(), ^{ [self finished:status]; });
    };
    self.task = task;
    BOOL started = [task launchAndReturnError:&error];
    [handle closeFile];
    if (!started) {
        self.task = nil;
        [self reportFailure:error.localizedDescription];
        return;
    }
    [self showProgress];
}

- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    return self.task.isRunning ? NSTerminateCancel : NSTerminateNow;
}
@end

int main(int argc, const char **argv) {
    // install.sh holds descriptor 9 open. The kernel releases this lock after
    // the shell and any children still using the workspace have exited.
    if (argc == 2 && strcmp(argv[1], "--lock-install-directory") == 0) {
        if (flock(9, LOCK_EX | LOCK_NB) == 0) return 0;
        if (errno == EWOULDBLOCK) return 75;
        perror("flock");
        return 1;
    }
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) MVInstaller *delegate = [[MVInstaller alloc] init];
        NSArray<NSString *> *arguments = NSProcessInfo.processInfo.arguments;
        NSUInteger test = [arguments indexOfObject:@"--test"];
        if (test != NSNotFound) {
            // An automated installation may only use a newly created, private directory.
            if (test + 2 != arguments.count) return 2;
            NSString *path = arguments.lastObject;
            if (!path.isAbsolutePath || mkdir(path.fileSystemRepresentation, 0700) != 0) return 2;
            delegate.testRoot = [NSURL fileURLWithPath:path isDirectory:YES];
        }
        app.delegate = delegate;
        [app run];
    }
    return 0;
}
