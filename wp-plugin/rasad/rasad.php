<?php
/**
 * Plugin Name:       Rasad Publisher
 * Description:       Receives translated articles from the Rasad workflow through a token-protected REST endpoint and creates posts (draft or published) with source attribution.
 * Version:           0.1.1
 * Requires at least: 6.0
 * Requires PHP:      7.4
 * Author:            Rasad
 * License:           GPL-2.0-or-later
 */

if (!defined('ABSPATH')) {
    exit;
}

define('RASAD_VERSION', '0.1.1');

function rasad_token_is_valid($request) {
    $stored = (string) get_option('rasad_token', '');
    $provided = (string) $request->get_header('x_rasad_token');
    if ($stored === '' || $provided === '') {
        return false;
    }
    return hash_equals($stored, $provided);
}

function rasad_find_post_by_source_url($source_url) {
    $ids = get_posts(array(
        'post_type'      => 'post',
        'post_status'    => 'any',
        'posts_per_page' => 1,
        'fields'         => 'ids',
        'meta_key'       => '_rasad_source_url',
        'meta_value'     => $source_url,
    ));
    return $ids ? (int) $ids[0] : 0;
}

function rasad_rest_check($request) {
    $urls = $request->get_param('urls');
    if (!is_array($urls)) {
        return new WP_Error('rasad_invalid_urls', 'urls must be an array', array('status' => 400));
    }
    $existing = array();
    foreach ($urls as $url) {
        $url = esc_url_raw((string) $url);
        if ($url !== '' && rasad_find_post_by_source_url($url)) {
            $existing[] = $url;
        }
    }
    return rest_ensure_response(array('existing' => $existing));
}

function rasad_rest_publish($request) {
    $source_url = esc_url_raw((string) $request->get_param('source_url'));
    $source_name = sanitize_text_field((string) $request->get_param('source_name'));
    $title = sanitize_text_field((string) $request->get_param('title'));
    if ($source_url === '' || $title === '') {
        return new WP_Error('rasad_missing_fields', 'source_url and title are required', array('status' => 400));
    }

    $existing_id = rasad_find_post_by_source_url($source_url);
    if ($existing_id) {
        return rest_ensure_response(array('status' => 'duplicate', 'id' => $existing_id));
    }

    $content = wp_kses_post((string) $request->get_param('content'));
    $excerpt = wp_kses_post((string) $request->get_param('excerpt'));

    $attribution = '<p class="rasad-source">' . sprintf(
        'منبع: <a href="%s" target="_blank" rel="noopener noreferrer">%s</a>',
        esc_url($source_url),
        esc_html($source_name !== '' ? $source_name : $source_url)
    ) . '</p>';
    $content = $content . $attribution;

    $category_ids = array();
    $categories = $request->get_param('categories');
    if (is_array($categories)) {
        foreach ($categories as $category_name) {
            $category_name = sanitize_text_field((string) $category_name);
            if ($category_name === '') {
                continue;
            }
            $term = term_exists($category_name, 'category');
            if (!$term) {
                $term = wp_insert_term($category_name, 'category');
                if (is_wp_error($term)) {
                    continue;
                }
            }
            $category_ids[] = (int) (is_array($term) ? $term['term_id'] : $term);
        }
    }

    $allow_publish = (bool) get_option('rasad_allow_publish', false);
    $requested_status = $request->get_param('status') === 'publish' ? 'publish' : 'draft';
    $post_status = ($allow_publish && $requested_status === 'publish') ? 'publish' : 'draft';

    $post_id = wp_insert_post(array(
        'post_title'    => $title,
        'post_content'  => $content,
        'post_excerpt'  => $excerpt,
        'post_status'   => $post_status,
        'post_category' => $category_ids,
        'meta_input'    => array(
            '_rasad_source_url'  => $source_url,
            '_rasad_source_name' => $source_name,
        ),
    ), true);

    if (is_wp_error($post_id)) {
        return new WP_Error('rasad_insert_failed', $post_id->get_error_message(), array('status' => 500));
    }

    return rest_ensure_response(array(
        'status' => $post_status === 'publish' ? 'published' : 'draft',
        'id'     => $post_id,
    ));
}

add_action('rest_api_init', function () {
    register_rest_route('rasad/v1', '/check', array(
        'methods'             => WP_REST_Server::CREATABLE,
        'callback'            => 'rasad_rest_check',
        'permission_callback' => 'rasad_token_is_valid',
        'args'                => array(
            'urls' => array('required' => true, 'type' => 'array'),
        ),
    ));
    register_rest_route('rasad/v1', '/posts', array(
        'methods'             => WP_REST_Server::CREATABLE,
        'callback'            => 'rasad_rest_publish',
        'permission_callback' => 'rasad_token_is_valid',
        'args'                => array(
            'source_url'  => array('required' => true, 'type' => 'string'),
            'title'       => array('required' => true, 'type' => 'string'),
            'content'     => array('type' => 'string'),
            'excerpt'     => array('type' => 'string'),
            'categories'  => array('type' => 'array'),
            'source_name' => array('type' => 'string'),
            'status'      => array('type' => 'string', 'default' => 'draft'),
        ),
    ));
});

add_action('admin_menu', function () {
    add_menu_page('Rasad', 'Rasad', 'manage_options', 'rasad', 'rasad_render_settings_page', 'dashicons-rss', 80);
    add_options_page('Rasad', 'Rasad', 'manage_options', 'rasad', 'rasad_render_settings_page');
});

function rasad_render_settings_page() {
    if (!current_user_can('manage_options')) {
        return;
    }
    if (isset($_POST['rasad_nonce']) && wp_verify_nonce($_POST['rasad_nonce'], 'rasad_settings')) {
        $token = isset($_POST['rasad_token']) ? sanitize_text_field(wp_unslash($_POST['rasad_token'])) : '';
        update_option('rasad_token', $token);
        update_option('rasad_allow_publish', isset($_POST['rasad_allow_publish']) ? 1 : 0);
        echo '<div class="updated notice"><p>تنظیمات ذخیره شد.</p></div>';
    }
    $token = get_option('rasad_token', '');
    $allow_publish = (bool) get_option('rasad_allow_publish', false);
    ?>
    <div class="wrap">
        <h1>Rasad</h1>
        <p>این توکن را در تنظیمات workflow قرار دهید؛ workflow آن را در هدر <code>X-Rasad-Token</code> می‌فرستد.</p>
        <form method="post">
            <?php wp_nonce_field('rasad_settings', 'rasad_nonce'); ?>
            <table class="form-table">
                <tr>
                    <th scope="row"><label for="rasad_token">توکن</label></th>
                    <td><input type="text" class="regular-text" id="rasad_token" name="rasad_token" value="<?php echo esc_attr($token); ?>" /></td>
                </tr>
                <tr>
                    <th scope="row">انتشار خودکار</th>
                    <td>
                        <label>
                            <input type="checkbox" name="rasad_allow_publish" value="1" <?php checked($allow_publish); ?> />
                            اجازه انتشار مستقیم؛ در غیر این صورت همه مطالب به صورت پیش‌نویس ذخیره می‌شوند.
                        </label>
                    </td>
                </tr>
            </table>
            <?php submit_button(); ?>
        </form>
    </div>
    <?php
}
