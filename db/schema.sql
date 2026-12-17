
/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;
DROP TABLE IF EXISTS `alignments`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `alignments` (
  `word_id` int NOT NULL,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `zh_chapter` smallint DEFAULT NULL,
  `zh_verse` smallint DEFAULT NULL,
  `strong_no` varchar(12) DEFAULT NULL,
  `zh_span` varchar(24) DEFAULT NULL,
  `zh_start` smallint DEFAULT NULL,
  `zh_end` smallint DEFAULT NULL,
  `src` enum('llm_local','llm','stat') NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`word_id`),
  KEY `k_ref` (`book_no`,`chapter`,`verse`),
  KEY `k_strong` (`strong_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `allusions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `allusions` (
  `nt_book` tinyint NOT NULL,
  `nt_ch` smallint NOT NULL,
  `nt_v` smallint NOT NULL,
  `ot_book` tinyint NOT NULL,
  `ot_ch` smallint NOT NULL,
  `ot_v` smallint NOT NULL,
  `passage_id` int NOT NULL,
  `cos` float NOT NULL,
  `confirmed` tinyint NOT NULL DEFAULT '0',
  PRIMARY KEY (`nt_book`,`nt_ch`,`nt_v`,`ot_book`,`ot_ch`,`ot_v`,`passage_id`),
  KEY `k_pid` (`passage_id`,`confirmed`,`cos`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `api_access_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `api_access_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `ts` datetime NOT NULL,
  `kind` enum('human','llm','bot','internal') NOT NULL,
  `method` varchar(8) NOT NULL,
  `route` varchar(120) NOT NULL,
  `path` varchar(255) NOT NULL,
  `status` smallint NOT NULL,
  `ms` smallint unsigned DEFAULT NULL,
  `ip` varchar(45) DEFAULT NULL,
  `ua` varchar(200) DEFAULT NULL,
  `agent` varchar(40) DEFAULT NULL,
  `host` varchar(40) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `k_ts` (`ts`),
  KEY `k_kind` (`kind`,`ts`),
  KEY `k_route` (`route`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `ayeka_chapters`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `ayeka_chapters` (
  `chapter_id` varchar(16) NOT NULL,
  `title` varchar(128) NOT NULL,
  `version` int NOT NULL DEFAULT '1',
  `content_json` longtext NOT NULL,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`chapter_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `ayeka_log`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `ayeka_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `chat_id` bigint NOT NULL,
  `chapter_id` varchar(16) NOT NULL,
  `node_id` varchar(64) DEFAULT NULL,
  `event` varchar(24) NOT NULL,
  `input_text` text,
  `output_text` text,
  `d_situation` int NOT NULL DEFAULT '0',
  `d_relation` int NOT NULL DEFAULT '0',
  `situation` int NOT NULL DEFAULT '0',
  `relation` int NOT NULL DEFAULT '0',
  `meta_json` text,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_chat` (`chat_id`,`created_at`),
  KEY `idx_node` (`chapter_id`,`node_id`,`event`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `ayeka_players`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `ayeka_players` (
  `chat_id` bigint NOT NULL,
  `user_id` bigint DEFAULT NULL,
  `username` varchar(64) DEFAULT NULL,
  `display_name` varchar(128) DEFAULT NULL,
  `chapter_id` varchar(16) NOT NULL DEFAULT 'ch01',
  `node_id` varchar(64) DEFAULT NULL,
  `situation` int NOT NULL DEFAULT '0',
  `relation` int NOT NULL DEFAULT '0',
  `flags_json` text,
  `vars_json` text,
  `npc_round` int NOT NULL DEFAULT '0',
  `npc_history` text,
  `pending_json` text,
  `node_entered_at` datetime DEFAULT NULL,
  `started_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `completed_at` datetime DEFAULT NULL,
  `runs` int NOT NULL DEFAULT '1',
  PRIMARY KEY (`chat_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `bibleml_signals`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `bibleml_signals` (
  `id` int NOT NULL AUTO_INCREMENT,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `kind` varchar(24) NOT NULL COMMENT 'person-shift/ambiguity/variant/discourse',
  `sub` varchar(40) DEFAULT NULL COMMENT 'genitive-chain 等細分',
  `status` varchar(16) NOT NULL COMMENT 'confirmed/hollow/hollow-weak',
  `pos_start` smallint DEFAULT NULL,
  `pos_end` smallint DEFAULT NULL,
  `payload` json DEFAULT NULL,
  `bl_version` varchar(16) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `k_ref` (`book_no`,`chapter`,`verse`),
  KEY `k_kind` (`kind`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='BibleML Level 1 信號（零 LLM 產生，見 bl_pilot/bml/）';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `books`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `books` (
  `book_no` tinyint NOT NULL,
  `osis` varchar(12) NOT NULL,
  `name_en` varchar(40) DEFAULT NULL,
  `name_zh` varchar(20) DEFAULT NULL,
  `testament` enum('OT','NT') NOT NULL,
  `genre` enum('記敘','律法','詩歌智慧','先知','論說','啟示') DEFAULT NULL,
  PRIMARY KEY (`book_no`),
  UNIQUE KEY `osis` (`osis`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `calib`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `calib` (
  `k` varchar(40) NOT NULL,
  `v` json NOT NULL,
  `note` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`k`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `canonical_motifs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `canonical_motifs` (
  `motif_id` int NOT NULL,
  `slug` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `motif_type` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'canonical_lexical_arc',
  `edge_tier` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'canonical_verified',
  `label_hint_en` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_en` varchar(160) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `title_zh` varchar(160) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `arc_summary_en` text COLLATE utf8mb4_unicode_ci,
  `arc_summary_zh` text COLLATE utf8mb4_unicode_ci,
  `meaning_shift_en` text COLLATE utf8mb4_unicode_ci,
  `meaning_shift_zh` text COLLATE utf8mb4_unicode_ci,
  `open_tension_en` text COLLATE utf8mb4_unicode_ci,
  `open_tension_zh` text COLLATE utf8mb4_unicode_ci,
  `stages_en_json` mediumtext COLLATE utf8mb4_unicode_ci,
  `stages_zh_json` mediumtext COLLATE utf8mb4_unicode_ci,
  `strength` float NOT NULL DEFAULT '0',
  `ot_books` smallint NOT NULL DEFAULT '0',
  `nt_books` smallint NOT NULL DEFAULT '0',
  `cross_t_xrefs` int NOT NULL DEFAULT '0',
  `covered_passages` int NOT NULL DEFAULT '0',
  `model` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` varchar(24) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'discovered',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`motif_id`),
  UNIQUE KEY `uk_slug` (`slug`),
  KEY `idx_status_strength` (`status`,`strength`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `chiasms`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chiasms` (
  `chiasm_id` int NOT NULL AUTO_INCREMENT,
  `book_no` tinyint DEFAULT NULL,
  `ref` varchar(60) DEFAULT NULL,
  `z` float DEFAULT NULL,
  `lift` float DEFAULT NULL,
  `n_units` tinyint DEFAULT NULL,
  `units` json DEFAULT NULL,
  PRIMARY KEY (`chiasm_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `chrono_anchors`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chrono_anchors` (
  `anchor_id` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `year_num` int NOT NULL COMMENT 'Negative=BC, Positive=AD (never 0)',
  `precision_years` tinyint NOT NULL DEFAULT '0',
  `era` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_en` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_zh` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_en` varchar(260) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_zh` varchar(260) COLLATE utf8mb4_unicode_ci NOT NULL,
  `summary_en` text COLLATE utf8mb4_unicode_ci,
  `summary_zh` text COLLATE utf8mb4_unicode_ci,
  `scripture_refs` json DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`anchor_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `chrono_constraints`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chrono_constraints` (
  `constraint_id` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `era` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `kind` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `subject_id` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_id` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `offset_years` int DEFAULT NULL,
  `duration_years` int DEFAULT NULL,
  `text_variant` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'shared',
  `b` tinyint unsigned NOT NULL,
  `c` smallint unsigned NOT NULL,
  `v_start` smallint unsigned NOT NULL,
  `v_end` smallint unsigned NOT NULL,
  `note_en` varchar(300) COLLATE utf8mb4_unicode_ci NOT NULL,
  `note_zh` varchar(300) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`constraint_id`),
  KEY `idx_cc_era` (`era`),
  KEY `idx_cc_bcv` (`b`,`c`,`v_start`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `chrono_events`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chrono_events` (
  `event_id` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `track` enum('kings','prophets','empires','events') COLLATE utf8mb4_unicode_ci NOT NULL,
  `sub_track` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `era` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_en` varchar(200) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_zh` varchar(200) COLLATE utf8mb4_unicode_ci NOT NULL,
  `summary_en` text COLLATE utf8mb4_unicode_ci,
  `summary_zh` text COLLATE utf8mb4_unicode_ci,
  `year_start` int NOT NULL COMMENT 'Default model start year (Negative=BC, Positive=AD)',
  `year_end` int NOT NULL COMMENT 'Default model end year',
  `is_approx` tinyint(1) NOT NULL DEFAULT '0',
  `uncertainty_years` smallint NOT NULL DEFAULT '0',
  `is_anchor` tinyint(1) NOT NULL DEFAULT '0',
  `anchor_id` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `b` tinyint unsigned DEFAULT NULL,
  `c` smallint unsigned DEFAULT NULL,
  `v_start` smallint unsigned DEFAULT NULL,
  `v_end` smallint unsigned DEFAULT NULL,
  `passage_id` int DEFAULT NULL,
  `kg_node_id` varchar(140) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `lat` decimal(9,6) DEFAULT NULL,
  `lng` decimal(9,6) DEFAULT NULL,
  `place_en` varchar(120) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `place_zh` varchar(120) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `importance` tinyint NOT NULL DEFAULT '2' COMMENT '1=major milestone, 2=standard, 3=detail',
  `proof_chain_json` json DEFAULT NULL,
  `model_overrides_json` json DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`event_id`),
  KEY `idx_ce_year` (`year_start`,`year_end`),
  KEY `idx_ce_track_era` (`track`,`era`),
  KEY `idx_ce_bcv` (`b`,`c`,`v_start`),
  KEY `idx_ce_pid` (`passage_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `chrono_models`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `chrono_models` (
  `model_key` varchar(48) COLLATE utf8mb4_unicode_ci NOT NULL,
  `axis` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `is_default` tinyint(1) NOT NULL DEFAULT '0',
  `label_en` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL,
  `label_zh` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL,
  `desc_en` text COLLATE utf8mb4_unicode_ci,
  `desc_zh` text COLLATE utf8mb4_unicode_ci,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`model_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `confession_prooftexts`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `confession_prooftexts` (
  `pt_id` int NOT NULL AUTO_INCREMENT,
  `pt_hash` varchar(32) NOT NULL,
  `doc_id` varchar(80) NOT NULL,
  `doc_title` varchar(200) NOT NULL,
  `tradition` varchar(32) NOT NULL,
  `article_ref` varchar(100) NOT NULL,
  `article_title` varchar(220) NOT NULL,
  `excerpt` varchar(320) NOT NULL,
  `book_no` tinyint unsigned NOT NULL,
  `chapter` smallint unsigned NOT NULL,
  `v_start` smallint unsigned NOT NULL,
  `v_end` smallint unsigned NOT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`pt_id`),
  UNIQUE KEY `uq_pt_hash` (`pt_hash`),
  KEY `idx_bcv` (`book_no`,`chapter`,`v_start`,`v_end`),
  KEY `idx_trad_doc` (`tradition`,`doc_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `cross_refs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `cross_refs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `from_book` tinyint DEFAULT NULL,
  `from_ch` smallint DEFAULT NULL,
  `from_v` smallint DEFAULT NULL,
  `to_book` tinyint DEFAULT NULL,
  `to_ch` smallint DEFAULT NULL,
  `to_v` smallint DEFAULT NULL,
  `to_v_end` smallint DEFAULT NULL,
  `votes` int DEFAULT '0',
  PRIMARY KEY (`id`),
  KEY `k_from` (`from_book`,`from_ch`,`from_v`),
  KEY `k_to` (`to_book`,`to_ch`,`to_v`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `entities`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `entities` (
  `strong_no` varchar(12) NOT NULL,
  `kind` enum('person','place','people','divine','ambiguous','notname','unknown') NOT NULL DEFAULT 'unknown',
  `name_orig` varchar(80) DEFAULT NULL,
  `name_zh` varchar(24) DEFAULT NULL,
  `name_en` varchar(40) DEFAULT NULL,
  `name_kjv` varchar(40) DEFAULT NULL,
  `translit` varchar(60) DEFAULT NULL,
  `zh_conf` float DEFAULT NULL,
  `zh_src` enum('stat','inferred','llm','llm_null','llm_local') DEFAULT NULL,
  `n_verses` smallint DEFAULT '0',
  `source` varchar(10) DEFAULT NULL,
  `is_current` tinyint(1) NOT NULL DEFAULT '1',
  PRIMARY KEY (`strong_no`),
  KEY `k_kind` (`kind`),
  KEY `k_zh` (`name_zh`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `historical_realia`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `historical_realia` (
  `atom_id` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `category` enum('realia','inscription','institution','cultural_code','anti_myth') COLLATE utf8mb4_unicode_ci NOT NULL,
  `culture_sphere` enum('egyptian','ane_mesopotamian','canaanite_israelite','persian','second_temple_jewish','greco_roman','general') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'general',
  `title_en` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_zh` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `triggers_json` json NOT NULL,
  `priority` tinyint NOT NULL DEFAULT '50',
  `material_fact_en` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `material_fact_zh` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `shared_vs_contrast_en` text COLLATE utf8mb4_unicode_ci,
  `shared_vs_contrast_zh` text COLLATE utf8mb4_unicode_ci,
  `modern_misreading_trap_en` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `modern_misreading_trap_zh` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `social_mechanism_en` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `social_mechanism_zh` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `consensus_tier` enum('tier_1','tier_2') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'tier_1',
  `provenance_json` json NOT NULL,
  `image_url` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `image_credit` varchar(260) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` enum('active','retired') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'active',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`atom_id`),
  KEY `idx_realia_cat_sphere` (`category`,`culture_sphere`,`status`),
  KEY `idx_realia_tier` (`consensus_tier`,`status`),
  KEY `idx_realia_prio` (`priority`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `kg_edges`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `kg_edges` (
  `edge_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `edge_key` char(40) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'SHA1(from_id|rel_type|to_id|source) for idempotent upsert',
  `from_id` varchar(140) COLLATE utf8mb4_unicode_ci NOT NULL,
  `to_id` varchar(140) COLLATE utf8mb4_unicode_ci NOT NULL,
  `rel_type` enum('FATHER_OF','MOTHER_OF','PARENT_OF','SPOUSE_OF','SIBLING_OF','ANCESTOR_OF','MEMBER_OF','FOUNDED','LIVED_IN','PART_OF_PLACE','NEAR_PLACE','AUTHORED','INTERACTED_WITH','LOCATED_IN','SAME_AS') COLLATE utf8mb4_unicode_ci NOT NULL,
  `evidence_verses` json NOT NULL COMMENT 'Array of verified {b,c,v} or OSIS verse refs',
  `evidence_note` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `confidence` float NOT NULL DEFAULT '1',
  `weight_score` float NOT NULL DEFAULT '1',
  `source` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'tipnr' COMMENT 'tipnr|openbible|oia_inferred',
  `license` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'CC-BY-4.0',
  `status` enum('active','retired') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'active',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`edge_id`),
  UNIQUE KEY `uk_edge_key` (`edge_key`),
  KEY `idx_from` (`from_id`,`status`,`rel_type`),
  KEY `idx_to` (`to_id`,`status`,`rel_type`),
  KEY `idx_rel` (`rel_type`,`status`),
  KEY `idx_source` (`source`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `kg_mentions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `kg_mentions` (
  `mention_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `node_id` varchar(140) COLLATE utf8mb4_unicode_ci NOT NULL,
  `b` tinyint unsigned NOT NULL,
  `c` smallint unsigned NOT NULL,
  `v` smallint unsigned NOT NULL,
  `passage_id` int unsigned DEFAULT NULL,
  `strong_no` varchar(24) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `source` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'tipnr',
  PRIMARY KEY (`mention_id`),
  UNIQUE KEY `uk_node_bcv` (`node_id`,`b`,`c`,`v`),
  KEY `idx_bcv` (`b`,`c`,`v`),
  KEY `idx_passage` (`passage_id`,`node_id`),
  KEY `idx_node` (`node_id`,`b`,`c`,`v`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `kg_nodes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `kg_nodes` (
  `node_id` varchar(140) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Canonical disambiguated ID, e.g. tipnr:Aaron@Exo.4.14-Heb',
  `kind` enum('person','place','group','other','book') COLLATE utf8mb4_unicode_ci NOT NULL,
  `sub_kind` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'TIPNR/OpenBible subtype e.g. Man, Woman, City, River, Tribe',
  `canonical_en` varchar(160) COLLATE utf8mb4_unicode_ci NOT NULL,
  `canonical_zh` varchar(160) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `aliases_en` json DEFAULT NULL COMMENT 'Array of English alternate names / spellings',
  `aliases_zh` json DEFAULT NULL COMMENT 'Array of Traditional Chinese (CUV) alternate names',
  `u_strong` varchar(24) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'Unified Strong number e.g. H0175',
  `strong_nos` json DEFAULT NULL COMMENT 'All normalized OT/NT Strong numbers e.g. ["H175","G2"]',
  `orig_forms` json DEFAULT NULL COMMENT 'Original Hebrew/Aramaic/Greek forms',
  `era_en` varchar(200) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `brief_en` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `brief_zh` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `short_en` text COLLATE utf8mb4_unicode_ci,
  `openbible_id` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `openbible_name` varchar(160) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `lat` decimal(9,6) DEFAULT NULL,
  `lng` decimal(9,6) DEFAULT NULL,
  `geo_confidence` int DEFAULT NULL COMMENT 'OpenBible identification confidence score (0-1000)',
  `geo_area` varchar(160) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'Tribal/regional area e.g. Judea, Egypt',
  `mention_count` int NOT NULL DEFAULT '0',
  `book_count` smallint NOT NULL DEFAULT '0',
  `ot_mentions` int NOT NULL DEFAULT '0',
  `nt_mentions` int NOT NULL DEFAULT '0',
  `first_b` tinyint unsigned DEFAULT NULL,
  `first_c` smallint unsigned DEFAULT NULL,
  `first_v` smallint unsigned DEFAULT NULL,
  `weight_score` float NOT NULL DEFAULT '0',
  `zh_source` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'entities_strong|verses_cuv|rule_tail|manual',
  `source` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'tipnr' COMMENT 'tipnr|openbible|bibleome',
  `license` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'CC-BY-4.0',
  `status` enum('active','merged','retired') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'active',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`node_id`),
  KEY `idx_kind` (`kind`,`status`),
  KEY `idx_canonical_en` (`canonical_en`),
  KEY `idx_canonical_zh` (`canonical_zh`),
  KEY `idx_ustrong` (`u_strong`),
  KEY `idx_openbible` (`openbible_id`),
  KEY `idx_weight` (`status`,`weight_score` DESC),
  KEY `idx_mentions` (`status`,`mention_count` DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `lexicon`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `lexicon` (
  `strong_no` varchar(12) NOT NULL,
  `original` varchar(80) DEFAULT NULL,
  `translit` varchar(120) DEFAULT NULL,
  `definition` text,
  PRIMARY KEY (`strong_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `link_notes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `link_notes` (
  `passage_id` int NOT NULL,
  `from_book` tinyint NOT NULL,
  `from_ch` smallint NOT NULL,
  `from_v` smallint NOT NULL,
  `note` varchar(300) DEFAULT NULL,
  `model` varchar(40) DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `retired` tinyint(1) NOT NULL DEFAULT '0' COMMENT '已退役：唔再服務。⚠️ 唔用 citations_ok 表示——嗰欄意思係引用驗證結果，而且已經俾 ⚑ 回報機制用緊，第三種用法會令三樣嘢分唔開',
  `retired_note` varchar(160) DEFAULT NULL,
  `lang` varchar(8) NOT NULL DEFAULT 'zh-HK' COMMENT 'ML-4：唔加呢欄嘅話英文註解會用同一條 PK 蓋咗中文（同 2026-08-12 allusions 嗰次一樣嘅陷阱）',
  `note_ver` smallint NOT NULL DEFAULT '1' COMMENT '版本：每次重新生成 +1。舊資料一律 1（2026-08-16 加版本前只有一份）',
  PRIMARY KEY (`passage_id`,`from_book`,`from_ch`,`from_v`,`lang`,`note_ver`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `llm_jobs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `llm_jobs` (
  `job_id` int NOT NULL AUTO_INCREMENT,
  `kind` varchar(20) DEFAULT NULL,
  `user_key` varchar(64) DEFAULT NULL,
  `payload` json DEFAULT NULL,
  `status` enum('queued','running','done','error') DEFAULT 'queued',
  `result` longtext,
  `error` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `finished_at` datetime DEFAULT NULL,
  PRIMARY KEY (`job_id`),
  KEY `k_st` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `lm_calls`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `lm_calls` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `ts` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `job` varchar(64) NOT NULL,
  `backend` enum('local','opus') NOT NULL,
  `ok` tinyint(1) NOT NULL,
  `sec` float NOT NULL DEFAULT '0',
  `note` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `k_job` (`job`),
  KEY `k_ts` (`ts`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `lxx_strong_bridge`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `lxx_strong_bridge` (
  `ot_strong` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `nt_strong` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ot_lemma` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `nt_lemma` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `ot_gloss` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `nt_gloss` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `bridge_tier` enum('primary','secondary','cognate') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'primary',
  `bridge_score` float NOT NULL DEFAULT '0',
  `is_stopword` tinyint(1) NOT NULL DEFAULT '0',
  `lxx_refs` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `source` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`ot_strong`,`nt_strong`),
  KEY `idx_nt` (`nt_strong`),
  KEY `idx_ot_score` (`ot_strong`,`is_stopword`,`bridge_score`),
  KEY `idx_nt_score` (`nt_strong`,`is_stopword`,`bridge_score`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `modern_oia_hashtag_i18n`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `modern_oia_hashtag_i18n` (
  `unit_id` varchar(96) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '1',
  `slug` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `label` varchar(120) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `why` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`unit_id`,`prompt_ver`,`slug`,`lang`),
  KEY `idx_mhi_slug_lang` (`slug`,`lang`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `modern_oia_hashtags`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `modern_oia_hashtags` (
  `unit_id` varchar(96) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '1',
  `slug` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `source` enum('application','insight','both') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'both',
  `active` tinyint(1) NOT NULL DEFAULT '1',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`unit_id`,`prompt_ver`,`slug`),
  KEY `idx_mh_slug_active` (`slug`,`active`,`unit_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `modern_oia_units`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `modern_oia_units` (
  `unit_id` varchar(96) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '1',
  `discipline` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `evidence_tier` enum('A','B','C') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'A',
  `title` varchar(240) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `subtitle` varchar(300) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `model` varchar(80) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'grok-4.6',
  `tacit_pack` varchar(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `content` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `mc_status` enum('verified','failed') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'verified',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`unit_id`,`lang`,`prompt_ver`),
  KEY `idx_mou_disc_lang` (`discipline`,`lang`,`mc_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `modern_sources_cache`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `modern_sources_cache` (
  `source_id` varchar(160) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_type` varchar(32) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'meta_analysis',
  `discipline` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `authors_json` json DEFAULT NULL,
  `year` smallint DEFAULT NULL,
  `venue` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `citation_count` int NOT NULL DEFAULT '0',
  `evidence_tier` enum('A','B','C') CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'B',
  `abstract` text CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci,
  `url` varchar(500) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `is_retracted` tinyint(1) NOT NULL DEFAULT '0',
  `fetched_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`source_id`),
  KEY `idx_msc_disc_tier` (`discipline`,`evidence_tier`,`is_retracted`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `motif_anchors`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `motif_anchors` (
  `motif_id` int NOT NULL,
  `stage` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `stage_order` tinyint NOT NULL DEFAULT '1',
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `passage_id` int DEFAULT NULL,
  `ref_en` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_zh` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `strongs_json` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '[]',
  `hub_score` float NOT NULL DEFAULT '0',
  `edge_tier` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'canonical_verified',
  PRIMARY KEY (`motif_id`,`book_no`,`chapter`,`verse`),
  KEY `idx_passage` (`passage_id`),
  KEY `idx_motif_order` (`motif_id`,`stage_order`,`book_no`,`chapter`,`verse`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `motif_passage_map`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `motif_passage_map` (
  `passage_id` int NOT NULL,
  `motif_id` int NOT NULL,
  `is_anchor` tinyint(1) NOT NULL DEFAULT '0',
  PRIMARY KEY (`passage_id`,`motif_id`),
  KEY `idx_motif` (`motif_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `motif_word_bridges`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `motif_word_bridges` (
  `motif_id` int NOT NULL,
  `strong_no` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `testament` enum('OT','NT') COLLATE utf8mb4_unicode_ci NOT NULL,
  `lemma` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `gloss` varchar(140) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `is_core` tinyint(1) NOT NULL DEFAULT '0',
  PRIMARY KEY (`motif_id`,`strong_no`),
  KEY `idx_strong` (`strong_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `movie_char_refs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `movie_char_refs` (
  `ref_id` int NOT NULL AUTO_INCREMENT,
  `asset_kind` enum('character','artifact_architecture') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'character',
  `asset_key` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `stage_id` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'default',
  `angle_tag` enum('front_3q','side_profile','back','plate') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'front_3q',
  `kg_node_id` varchar(120) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `character_class` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `era_costume_key` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `style_id` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'style1_fine_contour_line',
  `render_engine` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'banana',
  `image_path` varchar(500) COLLATE utf8mb4_unicode_ci NOT NULL,
  `qc_status` enum('draft','locked','rejected') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'draft',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`ref_id`),
  UNIQUE KEY `uq_asset_stage_angle` (`asset_kind`,`asset_key`,`stage_id`,`angle_tag`,`style_id`),
  KEY `idx_qc` (`qc_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_cross_lexical_edges`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_cross_lexical_edges` (
  `edge_id` int NOT NULL,
  `pid_a` int NOT NULL,
  `pid_b` int NOT NULL,
  `ref_a_en` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_a_zh` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_b_en` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_b_zh` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_a` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_b` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `cosine` float NOT NULL,
  `cross_testament` tinyint(1) NOT NULL DEFAULT '0',
  `critic_score` tinyint DEFAULT NULL,
  `reason_en` text COLLATE utf8mb4_unicode_ci,
  `reason_zh` text COLLATE utf8mb4_unicode_ci,
  `status` varchar(24) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'candidate',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`edge_id`),
  UNIQUE KEY `uk_pair` (`pid_a`,`pid_b`),
  KEY `idx_pida_status` (`pid_a`,`status`),
  KEY `idx_pidb_status` (`pid_b`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_doctrine_map`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_doctrine_map` (
  `mid` int NOT NULL AUTO_INCREMENT,
  `map_hash` varchar(32) NOT NULL,
  `ai_id` int NOT NULL,
  `passage_id` int NOT NULL,
  `lang` varchar(16) NOT NULL,
  `prompt_ver` smallint NOT NULL,
  `book_no` tinyint unsigned NOT NULL,
  `chapter` smallint unsigned NOT NULL,
  `v_start` smallint unsigned NOT NULL,
  `v_end` smallint unsigned NOT NULL,
  `locus_id` varchar(32) NOT NULL,
  `source_kind` varchar(16) NOT NULL,
  `claim_text` varchar(500) NOT NULL,
  `support_refs_json` json NOT NULL,
  `citations_legal` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`mid`),
  UNIQUE KEY `uq_map_hash` (`map_hash`),
  KEY `idx_locus` (`locus_id`,`is_active`),
  KEY `idx_pid_lang` (`passage_id`,`lang`,`is_active`),
  KEY `idx_bcv` (`book_no`,`chapter`,`v_start`,`v_end`,`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_event_entities`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_event_entities` (
  `oia_event_id` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `node_id` varchar(140) COLLATE utf8mb4_unicode_ci NOT NULL,
  `entity_type` enum('person','place') COLLATE utf8mb4_unicode_ci NOT NULL,
  `role` varchar(24) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'actor',
  PRIMARY KEY (`oia_event_id`,`node_id`,`role`),
  KEY `idx_oia_ent_node` (`node_id`,`entity_type`),
  KEY `idx_oia_ent_ev` (`oia_event_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_events`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_events` (
  `oia_event_id` varchar(100) COLLATE utf8mb4_unicode_ci NOT NULL,
  `passage_id` int NOT NULL,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `v_start` smallint NOT NULL,
  `v_end` smallint NOT NULL,
  `timeline_event_id` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `era` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `event_type` varchar(24) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'narrative',
  `verse_span` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_en` varchar(200) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_zh` varchar(200) COLLATE utf8mb4_unicode_ci NOT NULL,
  `summary_en` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `summary_zh` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `confidence` enum('explicit','inferred') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'explicit',
  `extractor` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'grok-cli',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`oia_event_id`),
  KEY `idx_oia_ev_passage` (`passage_id`),
  KEY `idx_oia_ev_book_ch` (`book_no`,`chapter`),
  KEY `idx_oia_ev_timeline` (`timeline_event_id`),
  KEY `idx_oia_ev_era` (`era`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_group_ai`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_group_ai` (
  `id` int NOT NULL AUTO_INCREMENT,
  `group_id` int NOT NULL,
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `prompt_ver` int NOT NULL DEFAULT '1',
  `model` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `content` json NOT NULL,
  `member_oia_versions` json DEFAULT NULL,
  `reverse_qa_json` json DEFAULT NULL,
  `retired` tinyint(1) NOT NULL DEFAULT '0',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_oia_group_ai_ver` (`group_id`,`lang`,`prompt_ver`),
  KEY `idx_oia_group_ai_lookup` (`group_id`,`lang`,`retired`,`prompt_ver`),
  CONSTRAINT `fk_oia_ga_group` FOREIGN KEY (`group_id`) REFERENCES `oia_groups` (`group_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_group_hashtag_i18n`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_group_hashtag_i18n` (
  `group_id` int NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '1',
  `slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `label` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `why` varchar(500) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`group_id`,`prompt_ver`,`slug`,`lang`),
  KEY `idx_ghi_slug_lang` (`slug`,`lang`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_group_hashtags`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_group_hashtags` (
  `group_id` int NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '1',
  `slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source` enum('application','insight','both') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'insight',
  `weight` float NOT NULL DEFAULT '1',
  `active` tinyint(1) NOT NULL DEFAULT '1',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`group_id`,`prompt_ver`,`slug`),
  KEY `idx_gh_slug_active` (`slug`,`active`,`source`,`group_id`),
  KEY `idx_gh_gid_active` (`group_id`,`active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_group_labels`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_group_labels` (
  `group_id` int NOT NULL,
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `subtitle` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`group_id`,`lang`),
  CONSTRAINT `fk_oia_gl_group` FOREIGN KEY (`group_id`) REFERENCES `oia_groups` (`group_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_group_members`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_group_members` (
  `group_id` int NOT NULL,
  `passage_id` int NOT NULL,
  `member_role` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'parallel',
  `sort_order` tinyint NOT NULL DEFAULT '0',
  PRIMARY KEY (`group_id`,`passage_id`),
  KEY `idx_oia_gm_passage` (`passage_id`),
  CONSTRAINT `fk_oia_gm_group` FOREIGN KEY (`group_id`) REFERENCES `oia_groups` (`group_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_groups`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_groups` (
  `group_id` int NOT NULL AUTO_INCREMENT,
  `slug` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL,
  `group_type` enum('synoptic','ot_in_nt','structural_cluster') COLLATE utf8mb4_unicode_ci NOT NULL,
  `is_pilot` tinyint(1) NOT NULL DEFAULT '0',
  `canonical_order` int NOT NULL DEFAULT '0',
  `meta_json` json DEFAULT NULL,
  `active` tinyint(1) NOT NULL DEFAULT '1',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`group_id`),
  UNIQUE KEY `uq_oia_groups_slug` (`slug`),
  KEY `idx_oia_groups_type_active` (`group_type`,`active`,`canonical_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_hashtag_labels`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_hashtag_labels` (
  `slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `label` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL,
  `description` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`slug`,`lang`),
  KEY `idx_lang_label` (`lang`,`label`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_hashtags`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_hashtags` (
  `slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `layer` tinyint NOT NULL DEFAULT '1',
  `category` varchar(48) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'open',
  `is_canonical` tinyint(1) NOT NULL DEFAULT '0',
  `aliases_json` json DEFAULT NULL,
  `passage_count` int NOT NULL DEFAULT '0',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`slug`),
  KEY `idx_cat_count` (`category`,`passage_count`),
  KEY `idx_canon_count` (`is_canonical`,`passage_count`),
  KEY `idx_layer_count` (`layer`,`passage_count`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_mesh_runs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_mesh_runs` (
  `passage_id` int NOT NULL,
  `book_no` tinyint NOT NULL,
  `timeline_event_id` varchar(64) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `era` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `event_count` tinyint NOT NULL DEFAULT '0',
  `status` enum('ok','empty','needs_review') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'ok',
  `extractor` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'grok-cli',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`passage_id`),
  KEY `idx_mesh_run_book` (`book_no`,`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_opposite_pairs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_opposite_pairs` (
  `opp_id` int NOT NULL,
  `pid_a` int NOT NULL,
  `pid_b` int NOT NULL,
  `book_a` tinyint NOT NULL,
  `ch_a` smallint NOT NULL,
  `vs_a` smallint NOT NULL,
  `book_b` tinyint NOT NULL,
  `ch_b` smallint NOT NULL,
  `vs_b` smallint NOT NULL,
  `ref_a_en` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_a_zh` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_b_en` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ref_b_zh` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_a` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_b` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `cosine` float NOT NULL DEFAULT '0',
  `cross_testament` tinyint(1) NOT NULL DEFAULT '0',
  `channel` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'oia_polarity',
  `tension_type` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'dialectical_polarity',
  `critic_score` tinyint NOT NULL DEFAULT '1',
  `headline_en` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `headline_zh` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `clash_en` text COLLATE utf8mb4_unicode_ci,
  `clash_zh` text COLLATE utf8mb4_unicode_ci,
  `context_diff_en` text COLLATE utf8mb4_unicode_ci,
  `context_diff_zh` text COLLATE utf8mb4_unicode_ci,
  `four_traditions_en` text COLLATE utf8mb4_unicode_ci,
  `four_traditions_zh` text COLLATE utf8mb4_unicode_ci,
  `status` varchar(24) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'rejected',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`opp_id`),
  UNIQUE KEY `uk_pair` (`pid_a`,`pid_b`),
  KEY `idx_status_type_score` (`status`,`tension_type`,`critic_score`),
  KEY `idx_pida` (`pid_a`),
  KEY `idx_pidb` (`pid_b`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_passage_hashtag_i18n`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_passage_hashtag_i18n` (
  `passage_id` int NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '10',
  `slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `label` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `why` varchar(500) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`passage_id`,`prompt_ver`,`slug`,`lang`),
  KEY `idx_slug_lang` (`slug`,`lang`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_passage_hashtags`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_passage_hashtags` (
  `passage_id` int NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '10',
  `slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `layer` tinyint NOT NULL DEFAULT '1',
  `source` enum('application','insight','both') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'both',
  `weight` float NOT NULL DEFAULT '1',
  `active` tinyint(1) NOT NULL DEFAULT '1',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`passage_id`,`prompt_ver`,`slug`),
  KEY `idx_slug_active` (`slug`,`active`,`source`,`passage_id`),
  KEY `idx_pid_active` (`passage_id`,`active`),
  KEY `idx_layer_slug_active` (`layer`,`slug`,`active`,`passage_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `oia_tension_index`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `oia_tension_index` (
  `tid` int NOT NULL AUTO_INCREMENT,
  `row_hash` varchar(32) NOT NULL,
  `ai_id` int NOT NULL,
  `passage_id` int NOT NULL,
  `lang` varchar(16) NOT NULL,
  `prompt_ver` smallint NOT NULL,
  `book_no` tinyint unsigned NOT NULL,
  `chapter` smallint unsigned NOT NULL,
  `v_start` smallint unsigned NOT NULL,
  `v_end` smallint unsigned NOT NULL,
  `locus_id` varchar(32) NOT NULL,
  `issue_id` varchar(64) DEFAULT NULL,
  `issue_text` varchar(500) NOT NULL,
  `tradition` varchar(32) NOT NULL,
  `reading_text` text NOT NULL,
  `support_refs_json` json NOT NULL,
  `citations_legal` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`tid`),
  UNIQUE KEY `uq_row_hash` (`row_hash`),
  KEY `idx_locus_trad` (`locus_id`,`tradition`,`is_active`),
  KEY `idx_bcv` (`book_no`,`chapter`,`v_start`,`v_end`,`is_active`),
  KEY `idx_pid_lang` (`passage_id`,`lang`,`is_active`),
  KEY `idx_issue` (`issue_id`,`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `para_marks`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `para_marks` (
  `source` varchar(8) NOT NULL COMMENT 'wlc=馬索拉 / web=WEB USFM',
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `kind` varchar(12) NOT NULL COMMENT 'pe/samekh=該節係段落最後一節；p=該節係段落第一節',
  PRIMARY KEY (`source`,`book_no`,`chapter`,`verse`,`kind`),
  KEY `k_ref` (`source`,`book_no`,`chapter`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='外部段落標記。wlc 做強制切點、web 做允許切點——兩者粒度差好遠，唔可以當同一回事';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `passage_ai`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `passage_ai` (
  `ai_id` int NOT NULL AUTO_INCREMENT,
  `passage_id` int NOT NULL,
  `kind` varchar(16) NOT NULL DEFAULT 'interpret',
  `lang` varchar(8) NOT NULL DEFAULT 'zh-HK',
  `content` json NOT NULL,
  `model` varchar(48) NOT NULL,
  `prompt_ver` smallint NOT NULL,
  `citations_ok` tinyint(1) NOT NULL DEFAULT '0',
  `hits` int NOT NULL DEFAULT '0',
  `flags` int NOT NULL DEFAULT '0',
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `retired` tinyint(1) NOT NULL DEFAULT '0' COMMENT '已退役：唔再服務。⚠️ 唔用 citations_ok 表示——嗰欄意思係引用驗證結果，而且已經俾 ⚑ 回報機制用緊，第三種用法會令三樣嘢分唔開',
  `retired_note` varchar(160) DEFAULT NULL,
  PRIMARY KEY (`ai_id`),
  UNIQUE KEY `uq_pid_kind_lang_ver` (`passage_id`,`kind`,`lang`,`prompt_ver`),
  KEY `k_pid` (`passage_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='IA-8 AI點講：按需生成、永久 cache。prompt_ver 令 prompt/模型升級唔使清舊 cache';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `passage_ai_flags`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `passage_ai_flags` (
  `passage_id` int NOT NULL,
  `flagger` varchar(64) NOT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `void` tinyint(1) NOT NULL DEFAULT '0' COMMENT '人手覆核後判定唔成立／測試票，唔再計數',
  `note` varchar(120) DEFAULT NULL,
  PRIMARY KEY (`passage_id`,`flagger`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='IA-8 回報去重：一個人撳幾多次都只算一票，否則一個人就可以令內容對所有人落架';
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `passage_story_scripts`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `passage_story_scripts` (
  `passage_id` int NOT NULL,
  `route_tier` enum('story','vision','poetic_visual','skip_non_narrative') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'story',
  `narrator_char_key` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `narrator_stage_id` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `cast_json` json DEFAULT NULL,
  `visual_context_json` json DEFAULT NULL,
  `script_en_json` json DEFAULT NULL,
  `script_zh_hk_json` json DEFAULT NULL,
  `guard_report_json` json DEFAULT NULL,
  `llm_model` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT 'qwen4-35b-a3b',
  `render_engine` varchar(32) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `shot_seeds_json` json DEFAULT NULL,
  `video_url_zh` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `video_url_en` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `status` enum('queued','pending_render','skipped','images_ready','rendered','failed') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'queued',
  `error_msg` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`passage_id`),
  KEY `idx_status` (`status`),
  KEY `idx_route` (`route_tier`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `passage_video`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `passage_video` (
  `passage_id` int NOT NULL,
  `status` enum('requested','running','published','error') NOT NULL DEFAULT 'requested',
  `stage` varchar(120) DEFAULT NULL,
  `job_id` varchar(32) DEFAULT NULL,
  `youtube_id` varchar(24) DEFAULT NULL,
  `ai_id` int DEFAULT NULL,
  `error` text,
  `requested_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `zh_updated_at` datetime DEFAULT NULL,
  `en_updated_at` datetime DEFAULT NULL,
  `mp4_url` varchar(255) DEFAULT NULL,
  `title` varchar(255) DEFAULT NULL,
  `duration_s` float DEFAULT NULL,
  `size_mb` float DEFAULT NULL,
  `voice` varchar(80) DEFAULT NULL,
  `en_mp4_url` varchar(255) DEFAULT NULL,
  `en_title` varchar(255) DEFAULT NULL,
  `en_duration_s` float DEFAULT NULL,
  `en_size_mb` float DEFAULT NULL,
  `en_voice` varchar(80) DEFAULT NULL,
  PRIMARY KEY (`passage_id`),
  KEY `idx_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `passage_visual_tags`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `passage_visual_tags` (
  `passage_id` int NOT NULL,
  `domain` varchar(40) COLLATE utf8mb4_unicode_ci NOT NULL,
  `item_key` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL,
  `confidence` enum('rule_exact','kg_linked','ref_exact','lexical_high','grok_verified') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'rule_exact',
  `source` varchar(40) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'layer_a',
  `cue_note` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`passage_id`,`domain`,`item_key`),
  KEY `idx_domain_item` (`domain`,`item_key`),
  KEY `idx_passage` (`passage_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `passages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `passages` (
  `passage_id` int NOT NULL AUTO_INCREMENT,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `v_start` smallint NOT NULL,
  `v_end` smallint NOT NULL,
  `n_verses` smallint NOT NULL,
  `method` varchar(16) NOT NULL DEFAULT 'algo',
  `title_zh` varchar(120) DEFAULT NULL,
  `title_en` varchar(160) DEFAULT NULL,
  `cut_score` float DEFAULT NULL,
  `n_allusions_confirmed` smallint DEFAULT '0',
  `n_allusions_candidate` smallint DEFAULT '0',
  `loss_pct` tinyint DEFAULT NULL,
  `chiasm_id` int DEFAULT NULL,
  `top_themes` varchar(120) DEFAULT NULL,
  `xref_in_count` smallint DEFAULT '0',
  `title_auto` varchar(120) DEFAULT NULL,
  `principle` varchar(220) DEFAULT NULL,
  `principle_type` enum('direct','abstracted') DEFAULT NULL,
  `sensitive_flag` tinyint(1) DEFAULT '0',
  `superscription` varchar(200) DEFAULT NULL,
  `turning_verse` smallint DEFAULT NULL,
  `cut_cue` varchar(80) DEFAULT NULL COMMENT '呢一刀由邊個來源決定（algo3）',
  `xt_var_pct` tinyint DEFAULT NULL,
  PRIMARY KEY (`passage_id`),
  UNIQUE KEY `u_seg` (`book_no`,`chapter`,`v_start`,`method`),
  KEY `k_ref` (`book_no`,`chapter`,`v_start`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `pastoral_cooccurrence`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `pastoral_cooccurrence` (
  `id` int NOT NULL AUTO_INCREMENT,
  `from_book` tinyint NOT NULL,
  `from_ch` smallint NOT NULL,
  `from_v` smallint NOT NULL DEFAULT '0',
  `to_book` tinyint NOT NULL,
  `to_ch` smallint NOT NULL,
  `to_v` smallint NOT NULL DEFAULT '0',
  `co_count` int NOT NULL,
  `pmi_score` float NOT NULL,
  `level` varchar(16) NOT NULL DEFAULT 'chapter',
  `cross_testament` tinyint(1) NOT NULL DEFAULT '0',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_pair` (`from_book`,`from_ch`,`from_v`,`to_book`,`to_ch`,`to_v`,`level`),
  KEY `idx_from` (`from_book`,`from_ch`,`from_v`),
  KEY `idx_to` (`to_book`,`to_ch`,`to_v`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `pastoral_struggle_map`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `pastoral_struggle_map` (
  `id` int NOT NULL AUTO_INCREMENT,
  `slug` varchar(64) NOT NULL,
  `label_zh` varchar(64) NOT NULL,
  `label_en` varchar(80) NOT NULL,
  `domain` varchar(48) NOT NULL,
  `emotion` varchar(32) NOT NULL,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `passage_id` int NOT NULL DEFAULT '0',
  `weight` int NOT NULL DEFAULT '1',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_slug_ch` (`slug`,`book_no`,`chapter`),
  KEY `idx_slug` (`slug`,`weight`),
  KEY `idx_emotion` (`emotion`,`weight`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `qa_answers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qa_answers` (
  `answer_id` int NOT NULL AUTO_INCREMENT,
  `query_id` int NOT NULL,
  `dossier_id` int NOT NULL,
  `lang` varchar(12) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'zh-HK',
  `thesis_summary` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `answer_json` longtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `answer_markdown` longtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `guard_passed` tinyint(1) NOT NULL DEFAULT '0',
  `guard_report_json` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `critic_score` tinyint DEFAULT NULL,
  `critic_report_json` text COLLATE utf8mb4_unicode_ci,
  `is_public_wiki` tinyint(1) NOT NULL DEFAULT '0',
  `model_used` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'grok-4.7-build-fast',
  `elapsed_ms` int NOT NULL DEFAULT '0',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`answer_id`),
  KEY `idx_query_lang` (`query_id`,`lang`),
  KEY `idx_public` (`is_public_wiki`,`lang`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `qa_dossiers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qa_dossiers` (
  `dossier_id` int NOT NULL AUTO_INCREMENT,
  `query_id` int NOT NULL,
  `dossier_version` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '1.0',
  `dossier_sha256` char(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `oia_corpus_count` int NOT NULL DEFAULT '0',
  `dossier_json` longtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `coverage_json` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `elapsed_ms` int NOT NULL DEFAULT '0',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`dossier_id`),
  KEY `idx_query` (`query_id`),
  KEY `idx_sha` (`dossier_sha256`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `qa_eval_runs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qa_eval_runs` (
  `run_id` int NOT NULL AUTO_INCREMENT,
  `benchmark_version` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `total_questions` int NOT NULL DEFAULT '0',
  `guard_pass_rate` float NOT NULL DEFAULT '0',
  `metrics_json` longtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `report_path` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`run_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `qa_queries`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `qa_queries` (
  `query_id` int NOT NULL AUTO_INCREMENT,
  `slug` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL,
  `raw_query` varchar(500) COLLATE utf8mb4_unicode_ci NOT NULL,
  `normalized_query` varchar(500) COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(12) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'zh-HK',
  `query_type` enum('concept','tension','situational','passage_history') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'concept',
  `query_plan_json` longtext COLLATE utf8mb4_unicode_ci,
  `embedding_json` longtext COLLATE utf8mb4_unicode_ci,
  `hit_count` int NOT NULL DEFAULT '1',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`query_id`),
  UNIQUE KEY `uq_norm_lang` (`normalized_query`(190),`lang`),
  KEY `idx_slug` (`slug`),
  KEY `idx_type` (`query_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `same_zh`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `same_zh` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `zh` varchar(16) NOT NULL,
  `strongs` varchar(160) NOT NULL,
  `n` tinyint NOT NULL,
  `conf` enum('high','low') NOT NULL DEFAULT 'low',
  PRIMARY KEY (`book_no`,`chapter`,`verse`,`zh`),
  KEY `book_no` (`book_no`,`chapter`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `same_zh_stat_bak_20260820_211031`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `same_zh_stat_bak_20260820_211031` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `zh` varchar(16) NOT NULL,
  `strongs` varchar(160) NOT NULL,
  `n` tinyint NOT NULL,
  `conf` enum('high','low') NOT NULL DEFAULT 'low',
  PRIMARY KEY (`book_no`,`chapter`,`verse`,`zh`),
  KEY `book_no` (`book_no`,`chapter`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `same_zh_stat_bak_20260820_211220`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `same_zh_stat_bak_20260820_211220` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `zh` varchar(16) NOT NULL,
  `strongs` varchar(160) NOT NULL,
  `n` tinyint NOT NULL,
  `conf` enum('high','low') NOT NULL DEFAULT 'low',
  PRIMARY KEY (`book_no`,`chapter`,`verse`,`zh`),
  KEY `book_no` (`book_no`,`chapter`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `scholar_crossovers`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `scholar_crossovers` (
  `pair_id` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `shared_slug` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `pair_type` enum('bible_x_discipline','discipline_x_discipline') COLLATE utf8mb4_unicode_ci NOT NULL,
  `domain_a` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `id_a` varchar(96) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_a` varchar(240) COLLATE utf8mb4_unicode_ci NOT NULL,
  `domain_b` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `id_b` varchar(96) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title_b` varchar(240) COLLATE utf8mb4_unicode_ci NOT NULL,
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `prompt_ver` smallint NOT NULL DEFAULT '1',
  `spark_pre_score` float NOT NULL DEFAULT '0',
  `spark_score` tinyint NOT NULL DEFAULT '0',
  `model` varchar(80) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `content` longtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `xc_status` enum('verified','failed') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'verified',
  `updated_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`pair_id`,`lang`,`prompt_ver`),
  KEY `idx_slug_lang_status` (`shared_slug`,`lang`,`xc_status`,`pair_type`,`spark_score`),
  KEY `idx_domain_a` (`domain_a`,`id_a`),
  KEY `idx_domain_b` (`domain_b`,`id_b`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `segment_cues`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `segment_cues` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `cue_type` varchar(12) NOT NULL,
  `evidence` varchar(60) DEFAULT NULL,
  PRIMARY KEY (`book_no`,`chapter`,`verse`,`cue_type`),
  KEY `book_no` (`book_no`,`chapter`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `segment_feedback`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `segment_feedback` (
  `id` int NOT NULL AUTO_INCREMENT,
  `passage_id` int DEFAULT NULL,
  `user_key` varchar(64) DEFAULT NULL,
  `note` varchar(255) DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `st_propositions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `st_propositions` (
  `prop_id` int NOT NULL AUTO_INCREMENT,
  `prop_hash` varchar(32) NOT NULL,
  `ai_id` int NOT NULL,
  `passage_id` int NOT NULL,
  `lang` varchar(16) NOT NULL,
  `prompt_ver` smallint NOT NULL,
  `book_no` tinyint unsigned NOT NULL,
  `chapter` smallint unsigned NOT NULL,
  `v_start` smallint unsigned NOT NULL,
  `v_end` smallint unsigned NOT NULL,
  `epoch` varchar(32) NOT NULL,
  `source_kind` varchar(24) NOT NULL,
  `subject` varchar(32) NOT NULL,
  `locus_id` varchar(32) NOT NULL,
  `predicate_text` varchar(600) NOT NULL,
  `strongs_json` json NOT NULL,
  `support_refs_json` json NOT NULL,
  `xref_weight` int NOT NULL DEFAULT '0',
  `consistency_role` varchar(16) NOT NULL DEFAULT 'SUPPORTS',
  `citations_legal` tinyint(1) NOT NULL DEFAULT '1',
  `is_active` tinyint(1) NOT NULL DEFAULT '1',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`prop_id`),
  UNIQUE KEY `uq_prop_hash` (`prop_hash`),
  KEY `idx_locus_sub` (`locus_id`,`subject`,`is_active`),
  KEY `idx_epoch_locus` (`epoch`,`locus_id`,`is_active`),
  KEY `idx_pid_lang` (`passage_id`,`lang`,`is_active`),
  KEY `idx_bcv` (`book_no`,`chapter`,`v_start`,`v_end`,`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `strong_df`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `strong_df` (
  `strong_no` varchar(12) NOT NULL,
  `df` int NOT NULL,
  `n_total` int NOT NULL,
  PRIMARY KEY (`strong_no`),
  KEY `k_df` (`df`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `strong_word_families`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `strong_word_families` (
  `strong_no` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL,
  `testament` enum('OT','NT') COLLATE utf8mb4_unicode_ci NOT NULL,
  `lemma` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `translit` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `pos` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `gloss_en` varchar(160) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `root_strong` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `root_gloss_en` varchar(160) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `df` int NOT NULL DEFAULT '0',
  `n_total` int NOT NULL DEFAULT '0',
  `is_stopword` tinyint(1) NOT NULL DEFAULT '0',
  `source_license` varchar(160) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`strong_no`),
  KEY `idx_root` (`root_strong`),
  KEY `idx_testament_stop` (`testament`,`is_stopword`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `user_bookmarks`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_bookmarks` (
  `bm_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `user_id` bigint unsigned NOT NULL,
  `client_key` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL,
  `kind` enum('bookmark','progress','highlight') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'bookmark',
  `book_no` smallint unsigned DEFAULT NULL,
  `chapter` smallint unsigned DEFAULT NULL,
  `v_start` smallint unsigned DEFAULT NULL,
  `passage_id` int unsigned DEFAULT NULL,
  `meta_json` text COLLATE utf8mb4_unicode_ci,
  `deleted` tinyint(1) NOT NULL DEFAULT '0',
  `updated_at_ms` bigint unsigned NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`bm_id`),
  UNIQUE KEY `uq_bm_user_key` (`user_id`,`client_key`),
  KEY `idx_bm_user_updated` (`user_id`,`updated_at_ms`),
  CONSTRAINT `fk_bm_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `user_email_codes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_email_codes` (
  `code_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `email` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `code_hash` char(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `attempts` tinyint unsigned NOT NULL DEFAULT '0',
  `expires_at` datetime NOT NULL,
  `used_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`code_id`),
  KEY `idx_email_codes_lookup` (`email`,`created_at`),
  KEY `idx_email_codes_expires` (`expires_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `user_identities`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_identities` (
  `identity_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `user_id` bigint unsigned NOT NULL,
  `provider` enum('google','apple','email') COLLATE utf8mb4_unicode_ci NOT NULL,
  `provider_sub` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `provider_email` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`identity_id`),
  UNIQUE KEY `uq_identity_provider_sub` (`provider`,`provider_sub`),
  KEY `idx_identity_user` (`user_id`),
  CONSTRAINT `fk_identities_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `user_notes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_notes` (
  `note_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `user_id` bigint unsigned NOT NULL,
  `client_key` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL,
  `book_no` smallint unsigned DEFAULT NULL,
  `chapter` smallint unsigned DEFAULT NULL,
  `v_start` smallint unsigned DEFAULT NULL,
  `passage_id` int unsigned DEFAULT NULL,
  `content` mediumtext COLLATE utf8mb4_unicode_ci NOT NULL,
  `deleted` tinyint(1) NOT NULL DEFAULT '0',
  `updated_at_ms` bigint unsigned NOT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`note_id`),
  UNIQUE KEY `uq_notes_user_key` (`user_id`,`client_key`),
  KEY `idx_notes_user_updated` (`user_id`,`updated_at_ms`),
  CONSTRAINT `fk_notes_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `user_sessions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_sessions` (
  `session_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `user_id` bigint unsigned NOT NULL,
  `refresh_token_hash` char(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `device_info` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `expires_at` datetime NOT NULL,
  `revoked_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`session_id`),
  UNIQUE KEY `uq_session_refresh_hash` (`refresh_token_hash`),
  KEY `idx_session_user` (`user_id`),
  KEY `idx_session_expires` (`expires_at`),
  CONSTRAINT `fk_sessions_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `user_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `email` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `display_name` varchar(120) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `lang` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'zh-HK',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  `last_login_at` datetime DEFAULT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uq_users_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `verse_anchors`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `verse_anchors` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `a_book` tinyint NOT NULL,
  `a_chapter` smallint NOT NULL,
  `a_verse` smallint NOT NULL,
  `level` enum('triple','double','single') NOT NULL,
  `cos` float DEFAULT NULL,
  `via` varchar(24) DEFAULT NULL,
  PRIMARY KEY (`book_no`,`chapter`,`verse`,`a_book`,`a_chapter`,`a_verse`),
  KEY `book_no` (`book_no`,`chapter`,`verse`,`level`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `verse_map`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `verse_map` (
  `source` varchar(10) NOT NULL,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `zh_chapter` smallint NOT NULL,
  `zh_verse` smallint NOT NULL,
  `zh_verse_end` smallint NOT NULL,
  `kind` enum('identity','shift','title','merge','split') NOT NULL DEFAULT 'identity',
  `note` varchar(80) DEFAULT NULL,
  PRIMARY KEY (`source`,`book_no`,`chapter`,`verse`),
  KEY `k_zh` (`book_no`,`zh_chapter`,`zh_verse`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `verse_metrics`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `verse_metrics` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `loss` float DEFAULT NULL,
  `loss_pct` tinyint DEFAULT NULL,
  `ctx_gap` float DEFAULT NULL,
  `ctx_gap_pct` tinyint DEFAULT NULL,
  `pericope_cos` float DEFAULT NULL,
  `ctx_gap_show` tinyint(1) DEFAULT '0',
  `xt_var` float DEFAULT NULL,
  `xt_var_pct` tinyint DEFAULT NULL,
  PRIMARY KEY (`book_no`,`chapter`,`verse`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `verses`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `verses` (
  `translation` varchar(10) NOT NULL,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `text` text NOT NULL,
  PRIMARY KEY (`translation`,`book_no`,`chapter`,`verse`),
  KEY `k_ref` (`book_no`,`chapter`,`verse`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `verses_cut_bak_20260818_1926`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `verses_cut_bak_20260818_1926` (
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `text` text CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `verses_reseg`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `verses_reseg` (
  `book_no` int NOT NULL,
  `chapter` int NOT NULL,
  `verse` int NOT NULL,
  `text_seg` text NOT NULL,
  `src` enum('llm_local','llm') NOT NULL DEFAULT 'llm_local',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`book_no`,`chapter`,`verse`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `words`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `words` (
  `word_id` int NOT NULL AUTO_INCREMENT,
  `source` varchar(10) NOT NULL,
  `book_no` tinyint NOT NULL,
  `chapter` smallint NOT NULL,
  `verse` smallint NOT NULL,
  `position` smallint NOT NULL,
  `surface` varchar(80) NOT NULL,
  `lemma` varchar(80) DEFAULT NULL,
  `strong_no` varchar(12) DEFAULT NULL,
  `morph` varchar(40) DEFAULT NULL,
  `translit` varchar(80) DEFAULT NULL,
  PRIMARY KEY (`word_id`),
  KEY `k_ref` (`book_no`,`chapter`,`verse`),
  KEY `k_strong` (`strong_no`),
  KEY `k_lemma` (`lemma`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_bookgloss`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_bookgloss` (
  `strong_no` varchar(12) NOT NULL,
  `book_no` tinyint NOT NULL,
  `zh` varchar(16) NOT NULL,
  `n` smallint NOT NULL,
  PRIMARY KEY (`strong_no`,`book_no`,`zh`),
  KEY `k_sn` (`strong_no`),
  KEY `k_bk` (`book_no`,`zh`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_bookgloss_bak_20260820_213305`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_bookgloss_bak_20260820_213305` (
  `strong_no` varchar(12) NOT NULL,
  `book_no` tinyint NOT NULL,
  `zh` varchar(16) NOT NULL,
  `n` smallint NOT NULL,
  PRIMARY KEY (`strong_no`,`book_no`,`zh`),
  KEY `k_sn` (`strong_no`),
  KEY `k_bk` (`book_no`,`zh`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_gloss`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_gloss` (
  `strong_no` varchar(12) NOT NULL,
  `zh` varchar(16) NOT NULL,
  `f` float NOT NULL,
  `n` int NOT NULL DEFAULT '0',
  `tot` int NOT NULL DEFAULT '0',
  `rk` tinyint NOT NULL,
  PRIMARY KEY (`strong_no`,`zh`),
  KEY `zh` (`zh`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_gloss_stat_bak`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_gloss_stat_bak` (
  `strong_no` varchar(12) NOT NULL,
  `zh` varchar(16) NOT NULL,
  `f` float NOT NULL,
  `rk` tinyint NOT NULL,
  PRIMARY KEY (`strong_no`,`zh`),
  KEY `zh` (`zh`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_pair`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_pair` (
  `zh` varchar(16) NOT NULL,
  `s1` varchar(12) NOT NULL,
  `s2` varchar(12) NOT NULL,
  `conf` enum('high','low') NOT NULL DEFAULT 'low',
  `n_co` smallint NOT NULL DEFAULT '0',
  `n1` smallint NOT NULL DEFAULT '0',
  `n2` smallint NOT NULL DEFAULT '0',
  PRIMARY KEY (`zh`,`s1`,`s2`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_pair_stat_bak_20260820_211031`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_pair_stat_bak_20260820_211031` (
  `zh` varchar(16) NOT NULL,
  `s1` varchar(12) NOT NULL,
  `s2` varchar(12) NOT NULL,
  `conf` enum('high','low') NOT NULL,
  PRIMARY KEY (`zh`,`s1`,`s2`),
  KEY `zh` (`zh`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
DROP TABLE IF EXISTS `zh_pair_stat_bak_20260820_211220`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `zh_pair_stat_bak_20260820_211220` (
  `zh` varchar(16) NOT NULL,
  `s1` varchar(12) NOT NULL,
  `s2` varchar(12) NOT NULL,
  `conf` enum('high','low') NOT NULL DEFAULT 'low',
  `n_co` smallint NOT NULL DEFAULT '0',
  `n1` smallint NOT NULL DEFAULT '0',
  `n2` smallint NOT NULL DEFAULT '0',
  PRIMARY KEY (`zh`,`s1`,`s2`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

