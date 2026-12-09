from PyQt5.QtWidgets import *#QApplication,QMainWindow,QWidget,QMessageBox
from src.CustomWidgets import *
from src.Dataset import *
from src.tools import simple_helpers
from PyQt5.QtGui import QKeySequence
from PyQt5.QtCore import QTimer
from PyQt5 import QtGui

import threading
import time
import sys
import pyqtgraph as pg
import numpy as np
import scipy.interpolate as sintp

class GUI():
    def __init__(self,file_path,settings):
        self.settings=settings
        self.dataset=Dataset(file_path)

        self.mode=self.settings["mode"]

        self.close=False
        self.assigned_points={}
        self.key_index={}
        i=0
        self.keys=self.settings["keys"].split(",")
        for key in self.keys:
            self.assigned_points[key]=None
            self.key_index[key]=i
            i+=1
        self.click_distance=float(self.settings["click_distance"])

        self.dataset.open()
        self.points=self.dataset.get_points()
        self.data_info=self.dataset.get_data_info()

        self.time=1
        self.z_float=0
        self.z=0
        self.scroll_per_z=float(self.settings["scroll_per_z"])
        self.T=self.data_info["T"]
        self.Tstr="/"+str(self.T)+" "
        self.D=self.data_info["D"]
        self.Dstr="/"+str(self.D)+" "

        self.W,self.H=self.data_info["W"],self.data_info["H"]

        self.helper=None
        self.signal=None
        self.highlighted=0
        self.follow=False
        self.align_mode=False
        self.anchor_ts=None

        self.app = QApplication(sys.argv)
        self.app.setWindowIcon(QtGui.QIcon('src/whale.png'))

        screen = self.app.primaryScreen()
        size = screen.size()
        self.settings["screen_w"]=size.width()//2
        self.settings["screen_h"]=size.height()
        self.fps=float(self.settings["fps"])

        self.win = Window(self)
        self.win.show()


    def start(self):
        self.timer=QTimer()
        self.timer.timeout.connect(lambda:self.respond("update_data"))
        self.last_update_t=time.time()
        self.respond("timer_start")
        self.app.exec()
        self.respond("timer_stop")
        self.dataset.close()

    def respond(self,key,val=None):
        if key=="close":
            self.close=True
        elif key=="update_assignments":
            for key,i_point in self.assigned_points.items():
                if i_point==val[1]:
                    self.assigned_points[key]=None
            if val[0]!=" ":
                self.assigned_points[val[0]]=val[1]
            self.update_assigned()
        elif key=="dtime_change":
            self.time=np.clip(self.time+val,1,self.data_info["T"])
            self.update_time()
        elif key=="time_change":
            self.time=val
            self.update_time()
        elif key=="set_anchor_ts":
            l=val.split(",")
            anchor_ts=[]
            for v in l:
                try:
                    anchor_ts.append(int(v))
                except:
                    pass
            self.anchor_ts=np.array(anchor_ts)
        elif key=="anchored_tchange":
            if self.anchor_ts is None or len(self.anchor_ts)==0:
                return
            if val==1:
                cands=np.array([*np.array(self.anchor_ts),*(np.array(self.anchor_ts)+self.T)])
                cands=cands[cands>self.time]
                if len(cands)==0:
                    return
                t_target=((cands.min()-1)%self.T)+1
                if t_target<1 or t_target>self.T:
                    return
            elif val==-1:
                cands=np.array([*np.array(self.anchor_ts),*(np.array(self.anchor_ts)-self.T)])
                cands=cands[cands<self.time]
                if len(cands)==0:
                    return
                t_target=((cands.max()-1)%self.T)+1
                if t_target<1 or t_target>self.T:
                    return
            else:
                print("not intended delta")
            self.respond("time_change",t_target)

        elif key=="annotated_tchange":
            if self.highlighted==0:
                return
            if val==1:
                annotated=np.nonzero(~np.isnan(self.points[self.time:,self.highlighted,0]))[0]
                if len(annotated)==0:
                    return
                else:
                    t_target=np.min(annotated)+self.time+1
            elif val==-1:
                annotated=np.nonzero(~np.isnan(self.points[:self.time-1,self.highlighted,0]))[0]
                if len(annotated)==0:
                    return
                else:
                    t_target=np.max(annotated)+1
            else:
                print("not intended delta")
            self.respond("time_change",t_target)

        elif key=="update_data":
            if self.close:
                return
            if self.z==-1:
                data={"image":self.dataset.get_frame(self.time-1).max(3)}
            else:
                data={"image":self.dataset.get_frame_z(self.time-1,self.z)}
            coords=self.points[self.time-1].copy()
            pt_type=np.full(coords.shape[0],-1)
            if self.helper is not None:
                nvalids=np.isnan(coords[:,0])
                coords[nvalids]=self.helper[self.time-1,nvalids]
                pt_type[nvalids]=-2

            for key,index in self.assigned_points.items():
                if index is not None:
                    pt_type[index]=self.key_index[key]
            pt_type[self.highlighted]=-3

            points=np.concatenate([coords,pt_type[:,None]],axis=1)
            self.plotpoints=points
            data["points"]=points

            label="Frame: "+str(self.time)+self.Tstr
            label+=" z: "+(str(self.z)+self.Dstr) if self.z>=0 else " z: max "
            dt=time.time()-self.last_update_t
            label+="fps: "+str(np.round(1/(dt+1e-10),1))
            data["label"]=label
            data["z"]=self.z
            self.win.figurewidget.update_data(data)
            self.update_presence()
            self.last_update_t=time.time()

        elif key=="fig_keypress":
            kkey=val[0]
            if kkey not in self.assigned_points.keys():
                if kkey=="d":
                    if self.z<0:
                        return
                    coords=self.plotpoints[:,:3]
                    valid=~np.isnan(coords[:,0])
                    if np.sum(valid)==0:
                        return
                    indices=np.nonzero(valid)[0]
                    dists=np.linalg.norm(coords[valid]-np.array([val[1],val[2],self.z])[None,:],axis=1)
                    am=np.argmin(dists)
                    if dists[am]<self.click_distance:
                        self.respond("delete_single",indices[am])
                    return
                elif kkey==self.settings["annotate_highlighted_key"]:
                    if self.highlighted==0:
                        print("No point highlighted")
                        return
                    else:
                        i_point=self.highlighted
                else:
                    print("key press",kkey)
                    return
            else:
                if self.assigned_points[kkey] is not None:
                    i_point=self.assigned_points[kkey]
                else:
                    print("No points assigned")
                    return
            coord=np.array([val[1],val[2],self.z]).astype(np.float32)
            if (-0.5<coord[0]<(self.W-0.5)) and (-0.5<coord[1]<(self.H-0.5)) and (-0.5<coord[2]<(self.D-0.5)):
                    self.points[self.time-1,i_point]=coord
            else:
                print("Point Outside Image")

        elif key=="highlight_change":
            if self.highlighted==0:
                return
            else:
                new_highlighted=((self.highlighted-1)+val)%self.data_info["N_points"]+1 #because indices starts at 1
                self.respond("highlight",new_highlighted)

        elif key=="delete_single":
            self.points[self.time-1,val,:]=np.nan
        elif key=="fig_click":
            if val[0]==1:
                if self.align_mode:
                    self.align_pts.append([val[1],val[2]])
                    n_pts_both=len(self.align_pts)//2
                    print("Points_from:",len(self.align_pts)-n_pts_both,"Points_to",n_pts_both)
                    if len(self.align_pts)==6:
                        self.align_image(self.align_pts)
                        print("Image Aligned")
                        self.align_pts=[]
                        self.win.imgedit_tab.align_mode_but.click()
                    return
                coords=self.plotpoints[:,:3]
                valid=~np.isnan(coords[:,0])
                if np.sum(valid)==0:
                    return
                indices=np.nonzero(valid)[0]
                dists=np.linalg.norm(coords[valid]-np.array([val[1],val[2],self.z])[None,:],axis=1)
                am=np.argmin(dists)
                if dists[am]<self.click_distance:
                    self.respond("highlight",indices[am])
            else:
                if self.mode=="onclick":
                    print("tracking from time="+str(self.time)+" x,y,z=",val[1],val[2],self.z)
                else:
                    print("coord:",val[1],val[2],self.z)
        elif key=="align_z_up":
            image=self.dataset.get_frame(self.time-1)
            kkey=str(self.time-1)+"/frame_orig"
            if kkey not in self.dataset.get_keys():
                self.dataset.set_data(kkey,image)
            c=self.win.imgedit_tab.get_align_channel()
            image[c,:,:,1:] = image[c,:,:,:-1]
            image[c,:,:,0] = 0
            self.dataset.set_frame(self.time-1,image,shape_change=True)
        elif key=="align_z_down":
            image=self.dataset.get_frame(self.time-1)
            kkey=str(self.time-1)+"/frame_orig"
            if kkey not in self.dataset.get_keys():
                self.dataset.set_data(kkey,image)
            c=self.win.imgedit_tab.get_align_channel()
            image[c,:,:,:-1] = image[c,:,:,1:]
            image[c,:,:,-1] = 0
            self.dataset.set_frame(self.time-1,image,shape_change=True)
        elif key=="align_mirror":
            image=self.dataset.get_frame(self.time-1)
            kkey=str(self.time-1)+"/frame_orig"
            if kkey not in self.dataset.get_keys():
                self.dataset.set_data(kkey,image)
            # add code to flip image
            image = np.flip(image,axis=1)
            self.dataset.set_frame(self.time-1,image,shape_change=True)     
        elif key=="revert_align":
            kkey=str(self.time-1)+"/frame_orig"
            c=self.win.imgedit_tab.get_align_channel()
            if kkey in self.dataset.get_keys():
                img=self.dataset.get_data(kkey)
                image=self.dataset.get_frame(self.time-1)
                image[c]=img[c]
                self.dataset.set_frame(self.time-1,image,shape_change=True)
        elif key=="fig_scroll":
            dz=val/self.scroll_per_z
            self.z_float=np.clip(self.z_float+dz,-1.5,self.D-0.5)
            self.update_z()
        elif key=="print_view_params":
            self.win.figurewidget.print_params()
        elif key=="view_change":
            self.win.figurewidget.update_params(val)
        elif key=="highlight":
            if self.highlighted==val:
                self.highlighted=0
                self.win.plots_tab.update_plot()
            else:
                self.highlighted=val
                self.win.plots_tab.update_plot()
        elif key=="khighlight":
            i_point=self.assigned_points[self.keys[val]]
            if i_point is None:
                return
            else:
                self.respond("highlight",i_point)
        elif key=="load_helper":
            if val=="":
                self.helper=None
            else:
                self.helper=self.dataset.get_helper(val)
        elif key=="renew_helpers":
            self.helper=None
            self.win.annotate_tab.renew_helper_list()
        elif key=="load_signal":
            if val=="":
                self.signal=None
            else:
                self.signal=self.dataset.get_signal(val)
                self.win.plots_tab.update_plot()
        elif key=="renew_signals":
            self.signal=None
            self.win.analysis_tab.renew_signal_list()
            self.win.plots_tab.update_plot()
        elif key=="follow":
            self.follow=val
        elif key=="save":
            self.dataset.set_points(self.points)
            print("Saved")
        elif key=="timer_stop":
            self.timer.stop()
        elif key=="timer_start":
            self.timer.start(int(1000/self.fps))
        elif key=="lin_intp":
            ti,tf=val
            if ti>tf:
                return
            locs=self.points[ti-1:tf,self.highlighted]
            if np.sum(~np.isnan(locs[0]))<2:
                print("At least 2 annotations needed")
                return
            isgt=~np.isnan(self.points[ti-1:tf,self.highlighted,0])
            gt_inds=np.nonzero(isgt)[0]
            not_gt_inds=np.nonzero(~isgt)[0]
            intp_func=sintp.interp1d(gt_inds, locs[gt_inds], kind='linear', axis=0, bounds_error=False, fill_value=np.nan)
            locs_res=intp_func(not_gt_inds)
            self.points[not_gt_inds+ti-1,self.highlighted,:]=locs_res
            print("Linearly Interpolated",self.highlighted,"from",ti,"to",tf)
        elif key=="delete":
            ti,tf=val
            if ti>tf:
                return
            self.points[ti-1:tf,self.highlighted,:]=np.nan
            print("Deleted",self.highlighted,"from",ti,"to",tf)
        elif key=="approve":
            if self.helper is None:
                print("No helper to approve")
                return
            ti,tf=val
            if ti>tf:
                return
            locs=self.helper[:,self.highlighted]
            not_gt=np.nonzero(np.isnan(self.points[ti-1:tf,self.highlighted,0]))[0]+ti-1
            self.points[not_gt,self.highlighted,:]=locs[not_gt]
            print("Approved",self.highlighted,"of helper",self.win.annotate_tab.get_current_helper_name(),"from",ti,"to",tf)
        elif key=="clahe":
            self.win.figurewidget.set_clahe(val)
        elif key=="mirror_x":
            self.win.figurewidget.set_mirror_x(val)
        elif key=="rotate":
            self.win.figurewidget.set_rotate(val)
        elif key=="flip":
            if "flips_manual" not in self.dataset.get_keys():
                flips_manual=np.full(self.data_info["T"],0)
            else:
                flips_manual=self.dataset.get_data("flips_manual")
            flips_manual[self.time-1]=1-flips_manual[self.time-1]
            self.dataset.set_data("flips_manual",flips_manual,overwrite=True)

            frame=self.dataset.get_frame(self.time-1)
            frame=np.flip(np.flip(frame,axis=1),axis=2)
            self.dataset.set_frame(self.time-1,frame,shape_change=True)

            self.points[self.time-1,:,:2]=np.array([self.W-1,self.H-1])[None,:]-self.points[self.time-1,:,:2]
            anchor=self.dataset.get_anchor()
            anchor[self.time-1]=np.array([self.W-1,self.H-1])[None,None,:]-anchor[self.time-1]
            self.dataset.set_anchor(anchor)
        elif key=="approve_frame":
            if self.helper is None:
                print("No helper to approve")
                return
            locs=self.helper[self.time-1]
            gt_locs=self.points[self.time-1]
            self.points[self.time-1]=np.where(np.isnan(gt_locs),locs,gt_locs)
        elif key=="approve_frame_assigned":
            if self.helper is None:
                print("No helper to approve")
                return
            assigned=[]
            for key,i_point in self.assigned_points.items():
                if i_point is not None:
                    assigned.append(i_point)
            if len(assigned)==0:
                print("None Assigned")
                return
            assigned=np.array(assigned)
            locs=self.helper[self.time-1][assigned]
            gt_locs=self.points[self.time-1][assigned]
            self.points[self.time-1][assigned]=np.where(np.isnan(gt_locs),locs,gt_locs)
        elif key=="custom_key":
            #define custom function
            if val=="z" or val=="x":
                if not hasattr(self,"flip_candidate"):
                    if "flip_candidate" in self.dataset.get_keys():
                        self.flip_candidate=self.dataset.get_data("flip_candidate")
                    else:
                        print("No flip candidates set")
                        return
                dt=self.flip_candidate-(self.time-1)
                if val=="z":
                    valid=dt<0
                    if valid.sum()<1:
                        return
                    self.respond("dtime_change",np.max(dt[valid]))
                else:
                    valid=dt>0
                    if valid.sum()<1:
                        return
                    self.respond("dtime_change",np.min(dt[valid]))
            if val in ["1","2","3","4","5","6","7","8"]:
                self.win.view_tab.on_off_channel(int(val))
            else:
                print("custom key:",val,"pressed")
        elif key=="update_name":
            if "point_names" not in self.data_info.keys():
                point_names=[str(n) for n in range(self.data_info["N_points"]+1)]
            else:
                point_names=self.data_info["point_names"]
            point_names[val[0]]=val[1]
            self.dataset.set_attr("point_names",point_names)
            self.data_info=self.dataset.get_data_info()
            self.win.pointbarwidget.update_names()
        elif key=="align_mode":
            self.align_mode=not self.align_mode
            if self.align_mode:
                self.align_pts=[]
        elif key=="print_frame_desc":
            if self.dataset.suffix!="h5":
                print("Only for h5 files")
            if "description" in self.dataset.data[str(self.time-1)].attrs.keys():
                print(self.dataset.data[str(self.time-1)].attrs["description"])
            else:
                print("No Description")

        else:
            #last_respond
            print(key,val)

    def align_image(self,pts):
        image=self.dataset.get_frame(self.time-1)
        kkey=str(self.time-1)+"/frame_orig"
        if kkey not in self.dataset.get_keys():
            self.dataset.set_data(kkey,image)

        pts=np.array(pts)
        almat=simple_helpers.get_opt_align(pts[[0,2,4]],pts[[1,3,5]])
        c=self.win.imgedit_tab.get_align_channel()
        image[c]=simple_helpers.apply_affine(image[c],almat)
        self.dataset.set_frame(self.time-1,image,shape_change=True)

    def update_time(self):
        if self.follow:
            if self.highlighted!=0:
                ztarg=self.points[self.time-1,self.highlighted,2]
                if not np.isnan(ztarg):
                    self.z_float=ztarg
                elif self.helper is not None:
                    ztarg_helper=self.helper[self.time-1,self.highlighted,2]
                    if not np.isnan(ztarg_helper):
                        self.z_float=ztarg_helper
            self.update_z()
        self.win.timesliderwidget.update_time()
        self.win.dashboard_tab.update_time()
        self.win.plots_tab.update_time()

    def update_presence(self):
        #0 for absent, 1 for present, 2 for highlighted absent, 3 for highlighted present
        presence=(~np.isnan(self.points[:,:,0])).astype(np.int16)
        presence[:,self.highlighted]+=2
        self.win.pointbarwidget.recolor(presence[self.time-1])
        self.win.dashboard_tab.recolor(presence)
        self.win.annotate_tab.highlight(self.highlighted)

    def update_z(self):
        self.z=np.clip(int(self.z_float+0.5),-1,self.D-1)

    def update_assigned(self):
        self.win.pointbarwidget.update_assigned()
        self.win.plots_tab.update_plot()

class Window(QMainWindow):
    def __init__(self,gui):
        super().__init__()
        self.gui=gui
        self.setWindowTitle("Tracking")
        self.resize(self.gui.settings["screen_w"]*4//5, self.gui.settings["screen_h"]*4//5)
        self.centralWidget = QWidget()
        self.setCentralWidget(self.centralWidget)
        if True:
            maingrid=QGridLayout()
            if True:
                topgrid=QGridLayout()
                if True:
                    self.topbar=UtilityBar(self.gui)
                    topgrid.addWidget(self.topbar)

                leftgrid=QGridLayout()
                if True:
                    self.pointbarwidget=PointBarWidget(self.gui)
                    self.figurewidget=Annotated3DFig(self.gui)
                    self.timesliderwidget=TimeSliderWidget(self.gui,self.gui.data_info["T"],10)
                    leftgrid.addWidget(self.pointbarwidget,0,0)
                    leftgrid.addWidget(self.figurewidget,1,0)
                    leftgrid.addWidget(self.timesliderwidget,2,0)
                    leftgrid.setRowStretch(0,0)
                    leftgrid.setRowStretch(1,1)
                    leftgrid.setRowStretch(2,0)

                rightgrid=QGridLayout()
                if True:
                    self.plotstab=QTabWidget()
                    #self.plotstab.setFixedSize(self.gui.settings["screen_w"]//5,self.gui.settings["screen_h"]//3)
                    if True:
                        self.dashboard_tab=DashboardTab(self.gui)
                        self.plotstab.setFixedSize(self.dashboard_tab.sizeHint().width(),self.gui.settings["screen_h"]//3)
                        self.plots_tab=PlotsTab(self.gui)
                        self.minimap_tab=MinimapTab(self.gui)

                        self.plotstab.addTab(self.dashboard_tab,"Dashboard")
                        self.plotstab.tabBar().setTabTextColor(0,QtGui.QColor(0,0,0))
                        self.plotstab.addTab(self.plots_tab,"Plots")
                        self.plotstab.tabBar().setTabTextColor(1,QtGui.QColor(0,0,0))
                        self.plotstab.addTab(self.minimap_tab,"Minimap")
                        self.plotstab.tabBar().setTabTextColor(2,QtGui.QColor(0,0,0))

                    self.controlstab=QTabWidget()
                    if True:
                        self.view_tab=ViewTab(self.gui)
                        self.imgedit_tab=ImgEditTab(self.gui)
                        self.annotate_tab=AnnotateTab(self.gui)
                        self.track_tab=TrackTab(self.gui)
                        self.analysis_tab=AnalysisTab(self.gui)

                        tabcount=0
                        self.controlstab.addTab(self.view_tab,"View")
                        self.controlstab.tabBar().setTabTextColor(tabcount,QtGui.QColor(0,0,0))
                        tabcount+=1
                        self.controlstab.addTab(self.imgedit_tab,"ImgEdit")
                        self.controlstab.tabBar().setTabTextColor(tabcount,QtGui.QColor(0,0,0))
                        tabcount+=1
                        self.controlstab.addTab(self.annotate_tab,"Annotate")
                        self.controlstab.tabBar().setTabTextColor(tabcount,QtGui.QColor(0,0,0))
                        tabcount+=1
                        self.controlstab.addTab(self.track_tab,"Track")
                        self.controlstab.tabBar().setTabTextColor(tabcount,QtGui.QColor(0,0,0))
                        tabcount+=1
                        self.controlstab.addTab(self.analysis_tab,"Analysis")
                        self.controlstab.tabBar().setTabTextColor(tabcount,QtGui.QColor(0,0,0))
                        tabcount+=1

                    self.gototimewidget=GoToTimeWidget(self.gui)
                    rightgrid.addWidget(self.plotstab,0,0)
                    rightgrid.addWidget(self.controlstab,1,0)
                    rightgrid.addWidget(self.gototimewidget,2,0)
                maingrid.addLayout(topgrid,0,0)
                maingrid.addLayout(leftgrid,1,0)
                maingrid.addLayout(rightgrid,1,1)
                maingrid.setColumnStretch(0,5)
                maingrid.setColumnStretch(1,1)
            self.centralWidget.setLayout(maingrid)

            #not widget dependent, global
            tkeys=self.gui.settings["tkeys"].split(",")
            tdeltas=[int(val) for val in self.gui.settings["tdeltas"].split(",")]
            for tkey,tdelta in zip(tkeys,tdeltas):
                short=QShortcut(QKeySequence(tkey), self)
                short.activated.connect(self.get_dtime_change_func(tdelta))

            next_annotated_keys=self.gui.settings["next_annotated_keys"].split(",")
            for key,delta in zip(next_annotated_keys,[-1,1]):
                short=QShortcut(QKeySequence(key), self)
                short.activated.connect(self.get_next_annotated_tchange_func(delta))

            next_anchored_keys=self.gui.settings["anchored_keys"].split(",")
            for key,delta in zip(next_anchored_keys,[-1,1]):
                short=QShortcut(QKeySequence(key), self)
                short.activated.connect(self.get_next_anchored_tchange_func(delta))

            highlight_change_keys=self.gui.settings["highlight_change_keys"].split(",")
            for key,delta in zip(highlight_change_keys,[-1,1]):
                short=QShortcut(QKeySequence(key), self)
                short.activated.connect(self.get_highlight_change_func(delta))

            custom_keys=self.gui.settings["custom_keys"].split(",")
            for key in custom_keys:
                short=QShortcut(QKeySequence(key), self)
                short.activated.connect(self.get_custom_key_func(key))

    def get_custom_key_func(self,key):
        def func():
            self.gui.respond("custom_key",key)
        return func

    def get_highlight_change_func(self,delta):
        def func():
            self.gui.respond("highlight_change",delta)
        return func

    def get_next_annotated_tchange_func(self,delta):
        def func():
            self.gui.respond("annotated_tchange",delta)
        return func

    def get_next_anchored_tchange_func(self,delta):
        def func():
            self.gui.respond("anchored_tchange",delta)
        return func

    def get_dtime_change_func(self,tdelta):
        def func():
            self.gui.respond("dtime_change",tdelta)
        return func

    def closeEvent(self,event):
        msgbox = QMessageBox(QMessageBox.Question, "", "Save and Quit?")
        msgbox.addButton(QMessageBox.Yes)
        msgbox.addButton(QMessageBox.No)
        msgbox.addButton(QMessageBox.Cancel)
        msgbox.setDefaultButton(QMessageBox.Cancel)
        reply = msgbox.exec()
        if reply == QMessageBox.Yes:
            self.gui.respond("save")
            self.gui.respond("close")
            event.accept()
        elif reply==QMessageBox.No:
            self.gui.respond("close")
            event.accept()
        else:
            event.ignore()
