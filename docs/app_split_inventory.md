Api 메서드 300개 · 5884줄 (app.py 전체 6522줄)

| 영역 | 새 모듈 | 메서드 수 | 줄 수 | 화면이 부르는 공개 메서드 |
|---|---|---:|---:|---:|
| 공정 설계·흐름(spec·flow·mat) | `api_design.py` | 76 | 1669 | 39 |
| QA 세션·아이템 추적 | `api_qa.py` | 30 | 869 | 20 |
| 장면 편집(.factoryio) | `api_scene.py` | 31 | 815 | 26 |
| Factory IO 연결·화면 | `api_fio.py` | 34 | 589 | 24 |
| 설정·창·기타 | `api_misc.py` | 34 | 434 | 15 |
| 작업 세이브·내보내기 | `api_worksave.py` | 18 | 398 | 10 |
| 프로젝트·I/O·편집 | `api_project.py` | 23 | 349 | 15 |
| AI 팀·자율 QA 에이전트 | `api_agent.py` | 17 | 300 | 11 |
| AI 연결·해설·레슨 | `api_ai.py` | 19 | 238 | 15 |
| PLC 실행·장치 | `api_plc.py` | 9 | 94 | 7 |
| 문제 고치기(fixer) | `api_fix.py` | 4 | 78 | 4 |
| 업데이트 | `api_update.py` | 5 | 51 | 4 |

### 공정 설계·흐름(spec·flow·mat) → `api_design.py`

공개(화면·MCP가 부름): `design_info`(8), `design_fix_start`(67), `design_fix_poll`(5), `design_fix_apply`(39), `wh_sort_set`(18), `stacker_info`(22), `stacker_set`(44), `stacker_slots`(26), `template_list`(11), `template_learn`(19), `template_plan`(19), `template_apply`(55), `template_status`(18), `equip_info`(71), `flow_lines`(9), `mat_flow`(16), `mat_store_sync`(35), `mat_keep_running`(19), `mat_flow_stamp`(7), `mat_flow_set`(8), `mat_emitter_apply`(36), `scene_spec_flow`(17), `scene_spec_continuous`(11), `scene_spec_station`(14), `design_station_apply`(20), `design_rebuild`(27), `design_crane_apply`(16), `design_crane_ship_apply`(16), `design_shared_lock`(17), `design_block_sensors`(66), `design_unit_apply`(16), `design_units_apply`(16), `design_continuous_apply`(12), `flow_edit_apply`(43), `trigger_info`(26), `trigger_set`(12), `trigger_auto`(30), `pace_info`(17), `pace_apply`(31), `equip_routine_set`(23), `equip_sort_set`(31), `sort_info`(18), `sort_set`(45), `scene_spec_suggest`(9), `scene_spec_branch`(14), `scene_spec_revise`(24), `scene_spec_poll`(5), `proven_info`(8), `scene_spec_save`(17), `opt_info`(16), `opt_try`(27)

내부: `_heal_scene`(45), `_design`(12), `_design_bootstrap`(61), `_design_repair`(37), `_design_observed`(18), `_layers_text`(10), `_clamp_line_steps`(13), `_design_commit`(22), `_sort_cfgs`(8), `_stacker_live`(11), `_stacker_file`(3), `_stacker_save`(41), `_stacker_clear`(23), `_mat_path`(2), `_mat_wh`(18), `_design_flow`(31), `_pace_meter`(6), `_routine_sensors`(10), `_spec_file`(4), `_proven_file`(3), `_proven_start`(40), `_spec_load`(11), `_item_segments`(24), `_opt_base_ins`(4), `_opt_compute`(16)

### QA 세션·아이템 추적 → `api_qa.py`

공개(화면·MCP가 부름): `qa_start`(90), `qa_probe_start`(30), `qa_probe_poll`(6), `qa_probe_stop`(5), `qa_feed`(10), `qa_feed_setup`(49), `qa_press_start`(13), `qa_restart`(51), `qa_state`(204), `qa_item_drop`(21), `qa_item`(46), `qa_ladder`(6), `qa_devs`(12), `qa_click`(47), `trial_info`(29), `trial_start`(18), `trial_poll`(4), `trial_stop`(4), `trial_revert`(13), `recent_events`(5)

내부: `_speed_watch`(29), `_qa_stalled_text`(23), `_struct_seen`(7), `_struct_check`(28), `_missing`(12), `_timing`(19), `_mark_lost`(27), `_track`(17), `_qa_equip`(7), `_qa_ladder`(37)

### 장면 편집(.factoryio) → `api_scene.py`

공개(화면·MCP가 부름): `part_info`(12), `part_settings_apply`(17), `part_design_apply`(29), `layout_diff`(25), `layout_move_apply`(44), `align_plan`(11), `align_apply`(20), `scene_open_check`(27), `scene_combo_apply`(60), `scene_add_emitter`(61), `scene_pick`(8), `scene_info`(19), `scene_live`(11), `scene_pulse`(35), `project_layout`(16), `scene_stamp`(7), `scene_wire_controls`(17), `scene_add_cameras`(15), `scene_top_cameras`(15), `scene_camera_edit`(19), `scene_camera`(28), `scene_scenes`(7), `scene_generate`(36), `scene_generate_poll`(7), `scene_open`(13), `project_set_scene`(25), `scene_swap`(149)

내부: `_part_ctx`(34), `_layout_snap`(6), `_ensure_top_cams`(25), `_scene_project`(17)

### Factory IO 연결·화면 → `api_fio.py`

공개(화면·MCP가 부름): `auto_setup_plan`(22), `auto_setup_apply`(26), `link_auto`(81), `fio_view`(15), `fio_stream`(9), `fio_embed`(14), `fio_embed_off`(9), `fio_view_info`(17), `fio_input`(9), `fio_controls`(29), `fio_ctl_state`(12), `fio_speed`(56), `fio_speed_toggle`(11), `fio_control`(44), `fio_refresh_start`(7), `fio_refresh_poll`(2), `fio_refresh_stop`(4), `fio_survey`(4), `opc_start`(20), `opc_stop`(5), `serial_ports`(3), `fio_connect`(46), `mb_server_start`(36), `mb_server_stop`(6), `fio_disconnect`(6)

내부: `_fio_pid`(11), `_fio_time_scale`(12), `_fio_shot`(10), `_fio_shot_crop`(19), `_fio_server`(8), `_ctl_use`(10), `_fio_pid`(6), `_fio_pause_direct`(16), `_serial_opener`(4)

### 설정·창·기타 → `api_misc.py`

공개(화면·MCP가 부름): `init`(5), `save_settings`(7), `set_key`(9), `list_models`(15), `manual_fix_begin`(26), `manual_fix_end`(38), `manual_fix_state`(3), `forget_recent`(3), `revert_il`(12), `save_edit`(8), `teach_opcode`(13), `suggest_opcodes`(11), `learn_from_csv`(11), `learn_from_csv_path`(17), `save_mapping`(30), `pick_template`(8), `training_csv`(14), `shutdown`(27)

내부: `__init__`(36), `_js`(16), `_js_pump`(14), `_speed_auto`(9), `_quiet`(5), `_decode_images`(15), `_tpl_ctx`(8), `_tpl_busy`(6), `_carrier_of`(17), `_need_emitter`(16), `_drop_recent`(3), `_block`(9), `_reopen`(9), `_raw_source`(5), `_program_name`(4), `_last_gxw`(5)

### 작업 세이브·내보내기 → `api_worksave.py`

공개(화면·MCP가 부름): `work_autosave`(6), `work_save`(26), `work_export_info`(13), `work_export`(100), `work_list`(5), `work_load`(21), `work_forget`(9), `save_as`(33), `export_file`(25), `export_gxw`(42)

내부: `_plc_keep_now`(16), `_plc_keep_start`(18), `_plc_resume`(27), `_work_auto`(10), `_work_conn`(15), `_export_template`(5), `_autosave_edit`(14), `_export_ins`(13)

### 프로젝트·I/O·편집 → `api_project.py`

공개(화면·MCP가 부름): `open_dialog`(16), `open_project`(67), `open_folder`(10), `new_project`(24), `apply_ladder`(24), `il_text`(10), `check_il`(20), `instruction_list`(4), `apply_il`(13), `apply_opcodes`(19), `open_program`(5), `pycode`(8), `gxw_plan`(9), `gxw_plan_for`(9), `set_title`(8)

내부: `_adopt_mapping`(31), `_project_json`(29), `_edit_file`(2), `_with_raw`(8), `_map_file`(3), `_mapping_for`(9), `_apply_mapping`(12), `_pycode`(9)

### AI 팀·자율 QA 에이전트 → `api_agent.py`

공개(화면·MCP가 부름): `mcp_info`(10), `qa_agent_start`(52), `qa_agent_poll`(4), `qa_agent_note`(16), `agent_guide_text`(79), `agent_note_text`(29), `qa_agent_stop`(5), `team_info`(4), `team_save`(13), `team_send`(27), `team_poll`(3), `team_stop`(12)

내부: `_bump_ui`(2), `_mcp_apply`(8), `_team_agent`(7), `_team_ensure`(17), `_halt_agent`(12)

### AI 연결·해설·레슨 → `api_ai.py`

공개(화면·MCP가 부름): `cli_status`(3), `cli_login`(8), `ai_test`(11), `ai_status`(55), `ai_wait`(3), `ai_wait_cancel`(3), `ask_start`(21), `tutor_topics`(3), `tutor_start`(44), `tutor_note`(7), `ask_stop`(5), `lesson_info`(19), `lesson_start`(11), `lesson_poll`(13), `lesson_stop`(5), `lesson_export`(16)

내부: `_llm`(3), `_ai_sig`(6), `_lesson_file`(2)

### PLC 실행·장치 → `api_plc.py`

공개(화면·MCP가 부름): `reset_mapping`(8), `plc_state`(10), `plc_run`(5), `plc_force`(12), `plc_write`(8), `plc_reset`(5), `rung_text`(17)

내부: `_plc_state_file`(8), `_swap_program`(21)

### 문제 고치기(fixer) → `api_fix.py`

공개(화면·MCP가 부름): `fix_start`(28), `fix_poll`(7), `fix_apply`(27), `fix_undo`(16)

내부: 

### 업데이트 → `api_update.py`

공개(화면·MCP가 부름): `update_check`(8), `update_state`(3), `update_apply`(19), `update_restart`(9)

내부: `_update_loop`(12)

## 아무 데서도 이름이 안 나오는 함수(후보)

- `agenttools.py:2351` `_arity` (3줄)
- `apiagent.py:274` `image_b64` (2줄)
- `app.py:3434` `manual_fix_state` (3줄)
- `app.py:5432` `fio_survey` (4줄)
- `fioembed.py:181` `_above` (10줄)
- `flowrules.py:2308` `_arrived` (8줄)
- `gxw_ladder\plc.py:423` `get_bit` (2줄)
- `gxw_ladder\plc.py:429` `set_bit` (2줄)
- `gxw_ladder\plc.py:432` `set_word` (2줄)
- `llm.py:590` `ollama_pick` (9줄)
- `matflow.py:31` `_ko` (6줄)
